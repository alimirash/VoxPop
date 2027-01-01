"""Dictation session controller: audio, TinyASR, IBus live typing and fallback."""
from __future__ import annotations

import logging
import queue
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from .asr.cloud import TranscribeError, transcribe
from .asr.tinyasr import TinyAsrBridge, TinyAsrError, model_for_language
from .audio.recorder import Recorder
from .core import config, models
from .core.session import (
    FOCUS_GRACE_MS,
    MIN_SECONDS,
    Session,
    resolve_backend,
    resolve_language,
)
from . import platform as plat

log = logging.getLogger("voxpop")

# Linux-only IBus helpers are imported lazily so the controller (and its tests)
# can run on Windows without gi/IBus installed.


class Controller(QObject):
    ev_events = Signal(object)
    ev_finish_events = Signal(object)
    ev_done = Signal()
    ev_bridge_error = Signal(str)
    ev_live_error = Signal(str)
    ev_setup = Signal(object)
    ev_focus = Signal(bool)
    ev_transcribed = Signal(str)
    ev_transcribe_error = Signal(str)
    ev_paste_done = Signal(bool, str)
    ev_hotkey = Signal()

    def __init__(self):
        super().__init__()
        self.state = "idle"
        self.sess: Session | None = None
        self._session_seq = 0
        self._hide_token = 0
        self._shutdown_done = False
        self.dialog = None

        config.CACHE.mkdir(parents=True, exist_ok=True)
        self.overlay = plat.create_overlay()
        if hasattr(self.overlay, "start"):
            self.overlay.start()
        self.ime = plat.create_ime(on_focus=lambda focused: self.ev_focus.emit(focused))
        if self.ime is not None:
            self.ime.start()
        self.bridge = TinyAsrBridge(
            config.BRIDGE,
            on_events=self.ev_events.emit,
            on_finish_events=self.ev_finish_events.emit,
            on_done=self.ev_done.emit,
            on_error=self.ev_bridge_error.emit,
        )
        self.rec = Recorder(on_chunk=self._on_rec_chunk)
        self.inserter = plat.create_inserter()

        self.ev_hotkey.connect(self.toggle)
        self.ev_events.connect(self._on_events)
        self.ev_finish_events.connect(self._on_finish_events)
        self.ev_done.connect(self._on_done)
        self.ev_bridge_error.connect(self._on_bridge_error)
        self.ev_live_error.connect(self._on_live_error)
        self.ev_setup.connect(self._on_setup)
        self.ev_focus.connect(self._on_focus)
        self.ev_transcribed.connect(self._on_cloud_text)
        self.ev_transcribe_error.connect(self._on_cloud_error)
        self.ev_paste_done.connect(self._on_paste_done)

        self.meter = QTimer(self)
        self.meter.setInterval(40)
        self.meter.timeout.connect(lambda: self.overlay.set_level(self.rec.level))

    # --- commands --------------------------------------------------------
    def handle(self, cmd: str):
        if cmd == "toggle":
            self.toggle()
        elif cmd == "settings":
            from .ui.qml_app import open_settings

            try:
                open_settings(self.overlay)
            except Exception:  # noqa: BLE001 - keep the daemon alive if QML fails
                log.exception("could not open the settings window")
        elif cmd == "meetings":
            from .ui.qml_app import open_meetings

            try:
                open_meetings()
            except Exception:  # noqa: BLE001
                log.exception("could not open the meeting window")
        elif cmd == "quit":
            self.shutdown()
            QApplication.instance().quit()
        elif cmd == "start":
            log.info("daemon started")
        elif cmd == "ping":
            pass

    def toggle(self):
        if self.state == "idle":
            self.start()
        elif self.state == "error":
            self._clear_error()
            self.start()
        elif self.state == "preparing":
            if self.sess is not None:
                self.sess.stop_requested = True
        elif self.state == "recording":
            self._stop_dictation()
        # finishing / processing / pasting / success: ignore repeated toggles

    # --- start -----------------------------------------------------------
    def start(self):
        # A meeting has exclusive ownership of live capture.  It does not hold
        # the microphone while transcribing or correcting files.
        from .meeting.controller import meeting_recording_active

        if meeting_recording_active():
            self._show_error("Meeting recording is active")
            return
        self._hide_token += 1
        self._stop_meter()
        raw_backend = config.env_value("VOXPOP_BACKEND", "tinyasr")
        backend = resolve_backend(raw_backend)
        self._session_seq += 1
        sess = Session(self._session_seq, backend)
        if backend == "tinyasr":
            sess.audio_queue = queue.Queue()
        self.sess = sess
        self.state = "preparing"
        self.overlay.show("recording")
        self.meter.start()
        try:
            self.rec.start()
        except Exception:  # noqa: BLE001
            log.exception("microphone start failed")
            self.meter.stop()
            self.sess = None
            self._show_error("Microphone unavailable")
            return
        if backend == "tinyasr":
            sess.pump_thread = threading.Thread(target=self._audio_pump, args=(sess,), daemon=True,
                                                name="voxpop-audio-pump")
            sess.pump_thread.start()
            threading.Thread(target=self._setup_tinyasr, args=(sess,), daemon=True,
                             name="voxpop-tinyasr-setup").start()
        else:
            self.state = "recording"

    def _on_rec_chunk(self, chunk):
        # Called on the PortAudio callback thread: keep this non-blocking.
        sess = self.sess
        if sess is None or sess.backend != "tinyasr" or sess.audio_queue is None:
            return
        try:
            sess.audio_queue.put_nowait(chunk)
        except Exception:  # noqa: BLE001
            log.exception("audio queue failed")

    def _audio_pump(self, sess: Session):
        q = sess.audio_queue
        if q is None:
            return
        while True:
            item = q.get()
            if item is None:
                break
            while not sess.ready.wait(0.05):
                if sess.cancel.is_set():
                    break
            if sess.cancel.is_set():
                continue
            try:
                self.bridge.push_audio(item)
            except Exception as e:  # noqa: BLE001
                log.warning("audio push failed: %s", e)
                if not sess.cancel.is_set():
                    self.ev_live_error.emit(str(e) or "TinyASR bridge stopped")
                break

    def _try_attach_ime(self):
        """Switch to the VoxPop IBus engine; returns (previous_engine, focused)."""
        if self.ime is None:
            return None, False
        from .platform.linux.ibus import (
            DEFAULT_ENGINE,
            ENGINE,
            current_engine,
            engine_installed,
            set_engine,
        )

        if not engine_installed():
            return None, False
        try:
            cur = current_engine()
            if cur == ENGINE and self.ime.is_focused():
                return DEFAULT_ENGINE, True
            prev = cur if cur and cur != ENGINE else DEFAULT_ENGINE
            if cur == ENGINE:
                # Stale engine from a crashed session; reset it first.
                set_engine(prev)
                time.sleep(0.15)
            self.ime.expect_focus()
            if not set_engine(ENGINE):
                if cur == ENGINE:
                    set_engine(prev)
                return None, False
            if self.ime.wait_focused(1.5):
                log.info("IBus live attach: prev=%s", prev)
                return prev, True
            log.info("IBus did not deliver focus_in within 1.5s; using paste fallback")
            set_engine(prev)
            return None, False
        except Exception:  # noqa: BLE001
            log.exception("IBus attach failed")
            return None, False

    def _setup_tinyasr(self, sess: Session):
        prev = None
        live = False
        error = ""
        try:
            lang = resolve_language(config.env_value("VOXPOP_LANGUAGE", "fa"))
            model = model_for_language(lang, models.MODELS_DIR)
            if not Path(model).is_file():
                raise TinyAsrError(f"TinyASR model for '{lang}' is not installed")
            vad = str(models.MODELS_DIR / "silero_vad.onnx")
            if not Path(vad).is_file():
                raise TinyAsrError("TinyASR VAD model is not installed")
            prev, live = self._try_attach_ime()
            if self.ime is None:
                prev, live = None, False
            info = self.bridge.preload(model, vad, timeout=20.0)
            langs = [str(x).lower() for x in (info.get("langs") or [])]
            if langs and lang not in langs:
                raise TinyAsrError(f"TinyASR model does not support language '{lang}'")
            self.bridge.start_session(lang)
        except Exception as e:  # noqa: BLE001
            log.exception("TinyASR setup failed")
            if live and prev is not None:
                from .platform.linux.ibus import set_engine

                set_engine(prev)
            prev, live = None, False
            error = str(e) or "TinyASR failed to start"
        self.ev_setup.emit({"sid": sess.id, "ok": not error, "prev_engine": prev,
                            "live": live, "error": error})

    def _on_setup(self, result: dict):
        sess = self.sess
        if sess is None or result.get("sid") != sess.id:
            # Stale setup: restore the engine if it was switched for this attempt.
            prev = result.get("prev_engine")
            if result.get("ok") and result.get("live") and prev and self.ime is not None:
                from .platform.linux.ibus import set_engine

                set_engine(prev)
            return
        if not result.get("ok"):
            self._abort_start(sess, result.get("error") or "TinyASR failed to start")
            return
        sess.prev_engine = result.get("prev_engine")
        sess.live_mode = bool(result.get("live")) and sess.prev_engine is not None
        self.state = "recording"
        sess.ready.set()
        log.info("TinyASR session ready: live=%s prev=%s", sess.live_mode, sess.prev_engine)
        if not sess.live_mode:
            if self.ime is not None:
                log.info("live IBus typing unavailable; falling back to paste on stop")
                self.overlay.set_state("recording", "Paste on stop")
            else:
                log.info("TinyASR session ready: final text will be inserted on stop")
        if sess.stop_requested:
            self._stop_dictation()

    def _abort_start(self, sess: Session, msg: str):
        sess.cancel.set()
        if sess.audio_queue is not None:
            sess.audio_queue.put(None)
        self._stop_meter()
        try:
            wav, _ = self.rec.stop()
            self._save_last_wav(wav)
        except Exception:  # noqa: BLE001
            log.exception("stopping recorder failed")
        self.sess = None
        self._show_error(msg)

    # --- bridge event callbacks (always on the Qt main thread) -----------
    def _on_events(self, events):
        sess = self.sess
        if sess is None or sess.backend != "tinyasr" or self.state not in ("recording", "finishing"):
            return
        upd = sess.transcript.apply(events)
        if sess.live_mode and not sess.focus_lost and self.ime is not None:
            if self.ime.is_focused():
                self._send_live_update(sess, upd["commit"], upd["preedit"])
            else:
                # Short IBus focus blips are common; buffer commits until focus
                # returns (or the grace timer switches to paste-on-stop).
                sess.pending_commit += upd["commit"]

    def _send_live_update(self, sess: Session, commit: str, preedit: str,
                          wait_ack: bool = False, timeout: float = 1.0) -> bool:
        commit = sess.pending_commit + commit
        sess.pending_commit = ""
        if self.ime is None:
            return False
        ok = self.ime.send_update(commit, preedit, wait_ack=wait_ack, timeout=timeout)
        if not ok:
            sess.focus_lost = True
        elif commit:
            sess.committed_prefix = sess.transcript.text
        return ok

    def _apply_finish(self, sess: Session, events):
        upd = sess.transcript.apply_finish(events)
        sess.final_text = sess.transcript.text
        if (sess.live_mode and not sess.focus_lost and self.ime is not None
                and self.ime.is_focused()):
            sess.final_committed = self._send_live_update(
                sess, upd["commit"], "", wait_ack=True, timeout=0.8)
        else:
            sess.final_committed = False
        sess.finish_applied = True

    def _on_finish_events(self, events):
        sess = self.sess
        if sess is None or sess.backend != "tinyasr" or self.state not in ("recording", "finishing"):
            return
        self._apply_finish(sess, events)

    def _on_done(self):
        sess = self.sess
        if sess is None or sess.backend != "tinyasr" or self.state != "finishing":
            return
        if not sess.finish_applied:
            self._apply_finish(sess, [])
        log.info("TinyASR finished: len=%d live=%s committed=%s focus_lost=%s duration=%.2f",
                 len(sess.final_text), sess.live_mode, sess.final_committed,
                 sess.focus_lost, sess.duration)
        self._restore_engine(sess)
        if sess.live_mode and sess.final_committed:
            if not sess.final_text.strip():
                self.sess = None
                if sess.duration < MIN_SECONDS:
                    self._hide_overlay_now()
                    self.state = "idle"
                else:
                    self._show_error("No speech detected")
                return
            self.sess = None
            self._finish_success()
            return
        # Fallback: either IME was unavailable, focus was lost, or IME rejected updates.
        text = self._remaining_text(sess)
        duration = sess.duration
        self.sess = None
        if not text.strip():
            if duration < MIN_SECONDS:
                self._hide_overlay_now()
                self.state = "idle"
            else:
                self._show_error("No speech detected")
            return
        self._start_paste(text)

    def _remaining_text(self, sess: Session) -> str:
        return sess.remaining_text()

    def _restore_engine(self, sess: Session | None):
        if sess is None or not sess.prev_engine or self.ime is None:
            return
        from .platform.linux.ibus import set_engine

        target = sess.prev_engine
        sess.prev_engine = None
        if not set_engine(target):
            log.warning("could not restore IBus engine %s", target)

    def _on_focus(self, focused: bool):
        sess = self.sess
        if sess is None or not sess.live_mode or self.ime is None:
            return
        sess.focus_token += 1
        if focused:
            if self.state == "recording" and not sess.focus_lost and sess.pending_commit:
                self._send_live_update(sess, "", sess.transcript.preedit)
            return
        if self.state != "recording" or sess.focus_lost:
            return
        token = sess.focus_token
        QTimer.singleShot(FOCUS_GRACE_MS,
                          lambda s=sess, t=token: self._check_focus_lost(s, t))

    def _check_focus_lost(self, sess: Session, token: int):
        if self.sess is not sess or sess.focus_token != token or sess.focus_lost:
            return
        if self.state != "recording" or self.ime is None or self.ime.is_focused():
            return
        log.info("focus lost during live dictation; rest will be pasted on stop")
        sess.focus_lost = True
        self.overlay.set_state("recording", "Paste on stop")

    def _on_bridge_error(self, msg: str):
        if self.state in ("recording", "finishing") and self.sess is not None \
                and self.sess.backend == "tinyasr":
            self._fail_active_session(msg)
        else:
            log.warning("TinyASR: %s", msg)

    def _on_live_error(self, msg: str):
        if self.state in ("recording", "finishing") and self.sess is not None:
            self._fail_active_session(msg)

    def _fail_active_session(self, msg: str):
        sess = self.sess
        if sess is None:
            return
        sess.cancel.set()
        if sess.audio_queue is not None:
            sess.audio_queue.put(None)
        self._stop_meter()
        if self.rec.stream is not None:
            try:
                wav, _ = self.rec.stop()
                self._save_last_wav(wav)
            except Exception:  # noqa: BLE001
                log.exception("stopping recorder failed")
        self._restore_engine(sess)
        self.sess = None
        self._show_error(msg or "TinyASR failed")

    # --- stop / finish ---------------------------------------------------
    def _stop_dictation(self):
        sess = self.sess
        if sess is None or self.state != "recording":
            return
        self._stop_meter()
        try:
            wav, dur = self.rec.stop()
        except Exception:  # noqa: BLE001
            log.exception("stopping recorder failed")
            wav, dur = b"", 0.0
        sess.duration = dur
        self._save_last_wav(wav)
        if sess.backend == "tinyasr":
            self.state = "finishing"
            self.overlay.set_state("processing")
            if sess.audio_queue is not None:
                sess.audio_queue.put(None)
            threading.Thread(target=self._finish_live_worker, args=(sess,), daemon=True,
                             name="voxpop-finish").start()
        else:
            if dur < MIN_SECONDS:
                self.sess = None
                self._hide_overlay_now()
                self.state = "idle"
                return
            self.state = "processing"
            self.overlay.set_state("processing")
            self._start_cloud_transcribe(sess, wav)

    def _finish_live_worker(self, sess: Session):
        try:
            if sess.pump_thread is not None:
                sess.pump_thread.join(timeout=30.0)
                if sess.pump_thread.is_alive():
                    raise TinyAsrError("TinyASR audio processing timed out")
            if sess.cancel.is_set():
                return
            self.bridge.finish_session()
        except Exception as e:  # noqa: BLE001
            log.exception("finishing TinyASR session failed")
            if not sess.cancel.is_set():
                self.ev_live_error.emit(str(e) or "TinyASR finish failed")

    def _start_cloud_transcribe(self, sess: Session, wav: bytes):
        url = config.load()["api_url"]

        def work():
            try:
                text = transcribe(wav, url)
            except TranscribeError as e:
                self.ev_transcribe_error.emit(str(e))
            except Exception:  # noqa: BLE001
                log.exception("transcription failed")
                self.ev_transcribe_error.emit("Transcription failed")
            else:
                self.ev_transcribed.emit(text)

        threading.Thread(target=work, daemon=True, name="voxpop-cloud").start()

    def _on_cloud_text(self, text: str):
        sess = self.sess
        if sess is None or sess.backend != "openai" or self.state != "processing":
            return
        self.sess = None
        if not text.strip():
            self._show_error("No speech detected")
            return
        self._start_paste(text.strip())

    def _on_cloud_error(self, msg: str):
        sess = self.sess
        if sess is None or sess.backend != "openai":
            return
        self.sess = None
        self._show_error(msg)

    # --- paste fallback --------------------------------------------------
    def _start_paste(self, text: str):
        self.state = "pasting"
        # The GNOME capsule only knows recording/processing/success; the QML
        # overlay has a dedicated "pasting" state.
        self.overlay.set_state("pasting" if plat.is_windows() else "processing")

        def work():
            try:
                prev = self.inserter.snapshot()
                self.inserter.set_clipboard(text)
            except Exception:  # noqa: BLE001
                log.exception("clipboard failed")
                self.ev_paste_done.emit(False, "Clipboard failed")
                return
            try:
                time.sleep(0.15)
                self.inserter.paste()
            except Exception:  # noqa: BLE001
                log.exception("text insertion failed")
                message = ("Insertion failed" if plat.is_windows()
                           else "Paste failed - text is on clipboard")
                self.ev_paste_done.emit(False, message)
                return
            time.sleep(0.35)
            try:
                self.inserter.restore(prev)
            except Exception:  # noqa: BLE001
                log.exception("clipboard restore failed")
            self.ev_paste_done.emit(True, "")

        threading.Thread(target=work, daemon=True, name="voxpop-paste").start()

    def _on_paste_done(self, ok: bool, msg: str):
        if ok:
            self._finish_success()
        else:
            self._show_error(msg or "Paste failed", hide_ms=5000)

    # --- overlay/state helpers -------------------------------------------
    def _stop_meter(self):
        if self.meter.isActive():
            self.meter.stop()

    def _save_last_wav(self, wav: bytes):
        if not wav:
            return
        try:
            config.CACHE.mkdir(parents=True, exist_ok=True)
            (config.CACHE / "last.wav").write_bytes(wav)
        except OSError:
            log.exception("could not save last.wav")

    def _finish_success(self):
        self.state = "success"
        self.overlay.set_state("success")
        token = self._hide_token
        QTimer.singleShot(450, lambda: self._after_success(token))

    def _after_success(self, token: int):
        if token != self._hide_token:
            return
        self.overlay.hide()
        if self.state == "success":
            self.state = "idle"

    def _show_error(self, msg: str, hide_ms: int = 4000):
        self._stop_meter()
        self._hide_token += 1
        self.state = "error"
        self.sess = None
        self.overlay.error(msg)
        token = self._hide_token
        QTimer.singleShot(hide_ms, lambda: self._after_error_hide(token))

    def _after_error_hide(self, token: int):
        if token != self._hide_token:
            return
        self.overlay.hide()
        if self.state == "error":
            self.state = "idle"

    def _clear_error(self):
        self._hide_token += 1
        self.overlay.hide()

    def _hide_overlay_now(self):
        self._hide_token += 1
        self.overlay.hide()

    # --- shutdown --------------------------------------------------------
    def shutdown(self):
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._hide_token += 1
        self._stop_meter()
        # Finalize a meeting recording before the Qt event loop disappears.
        # Doing this only when the meeting UI was loaded keeps dictation
        # startup free of meeting imports and filesystem scans.
        import sys

        qml_app = sys.modules.get("voxpop.ui.qml_app")
        backend = qml_app.meeting_backend() if qml_app is not None and hasattr(qml_app, "meeting_backend") else None
        if backend is not None:
            try:
                backend.controller.shutdown()
            except Exception:  # noqa: BLE001
                log.exception("meeting shutdown failed")
        sess = self.sess
        self.sess = None
        if sess is not None:
            sess.cancel.set()
            if sess.audio_queue is not None:
                sess.audio_queue.put(None)
            self._restore_engine(sess)
        if self.rec.stream is not None:
            try:
                wav, _ = self.rec.stop()
                self._save_last_wav(wav)
            except Exception:  # noqa: BLE001
                log.exception("stopping recorder failed")
        try:
            self.overlay.hide()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.bridge.close()
        except Exception:  # noqa: BLE001
            log.exception("closing TinyASR bridge failed")
        if self.ime is not None:
            try:
                self.ime.stop()
            except Exception:  # noqa: BLE001
                log.exception("stopping IME server failed")
        try:
            self.overlay.stop()
        except Exception:  # noqa: BLE001
            log.exception("stopping overlay server failed")
