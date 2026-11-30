"""Floating pill UI + minimal settings dialog."""
import math
import time

from PySide6.QtCore import QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QVBoxLayout, QWidget)

import config

RECORDING, PROCESSING, SUCCESS, ERROR = "recording", "processing", "success", "error"
W, H, M = 380, 64, 16          # pill size and shadow margin
N_BARS = 30
RED, GREEN, AMBER = QColor(255, 69, 58), QColor(48, 209, 88), QColor(255, 214, 10)


class Pill(QWidget):
    dismissed = Signal()
    retry = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(W + 2 * M, H + 2 * M)
        self.state, self.msg, self.retryable = RECORDING, "", True
        self.levels = [0.0] * N_BARS
        self.t0, self.frozen = time.monotonic(), 0.0
        self.tick = QTimer(self)
        self.tick.setInterval(33)
        self.tick.timeout.connect(self.update)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(140)
        self.setWindowTitle("VoxPop")

    # --- control -------------------------------------------------------
    def _show(self):
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
            self.fade.setStartValue(0.0)
            self.fade.setEndValue(1.0)
            self.fade.start()
            self.tick.start()
        self.activateWindow()

    def begin(self):
        self.state, self.msg = RECORDING, ""
        self.levels = [0.0] * N_BARS
        self.t0 = time.monotonic()
        self._show()

    def push_level(self, v: float):
        self.levels.append(0.55 * v + 0.45 * self.levels[-1])
        self.levels.pop(0)

    def set_state(self, state: str):
        if self.state == RECORDING:
            self.frozen = time.monotonic() - self.t0
        self.state = state
        self.update()

    def set_error(self, msg: str, retryable: bool = True):
        self.retryable = retryable
        if self.state == RECORDING:
            self.frozen = time.monotonic() - self.t0
        self.state, self.msg = ERROR, msg
        self._show()

    def hide_pill(self):
        self.tick.stop()
        self.hide()

    # --- input ---------------------------------------------------------
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.dismissed.emit()

    def mousePressEvent(self, e):
        if self.state == ERROR:
            self.retry.emit()

    # --- painting ------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        now = time.monotonic()
        body = QRectF(M, M, W, H)

        p.setPen(Qt.NoPen)
        for i in range(12):  # soft shadow
            p.setBrush(QColor(0, 0, 0, 7))
            p.drawRoundedRect(body.adjusted(-i, -i + 4, i, i + 4), H / 2 + i, H / 2 + i)
        p.setBrush(QColor(26, 26, 30, 238))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawRoundedRect(body.adjusted(.5, .5, -.5, -.5), H / 2, H / 2)

        cx, cy = M + 34, M + H / 2
        self._indicator(p, cx, cy, now)

        font = QFont(self.font())
        font.setPointSizeF(10.5)
        p.setFont(font)
        x0, x1 = M + 64, M + W - 86

        if self.state == ERROR:
            p.setPen(QColor(255, 255, 255, 220))
            txt = p.fontMetrics().elidedText(self.msg, Qt.ElideRight, int(M + W - 100 - x0))
            p.drawText(QRectF(x0, M, M + W - 100 - x0, H), Qt.AlignVCenter | Qt.AlignLeft, txt)
            p.setPen(QColor(10, 132, 255))
            p.drawText(QRectF(M + W - 90, M, 66, H), Qt.AlignVCenter | Qt.AlignRight,
                       "Retry" if self.retryable else "Esc")
            return

        self._bars(p, x0, x1, cy, now)
        elapsed = (now - self.t0) if self.state == RECORDING else self.frozen
        mono = QFont("monospace")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSizeF(10.5)
        p.setFont(mono)
        p.setPen(QColor(255, 255, 255, 190 if self.state == RECORDING else 100))
        p.drawText(QRectF(M + W - 80, M, 58, H), Qt.AlignVCenter | Qt.AlignRight,
                   f"{int(elapsed) // 60}:{int(elapsed) % 60:02d}")

    def _indicator(self, p, cx, cy, now):
        p.setBrush(Qt.NoBrush)
        if self.state == RECORDING:
            pulse = 0.5 + 0.5 * math.sin(now * 4)
            c = QColor(RED); c.setAlpha(int(40 + 40 * pulse))
            p.setPen(Qt.NoPen); p.setBrush(c)
            p.drawEllipse(QPointF(cx, cy), 7 + 5 * pulse, 7 + 5 * pulse)
            p.setBrush(RED)
            p.drawEllipse(QPointF(cx, cy), 5.5, 5.5)
        elif self.state == PROCESSING:
            pen = QPen(QColor(255, 255, 255, 220), 2.4); pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(cx - 8, cy - 8, 16, 16), int(-(now * 330) % 360 * 16), 100 * 16)
        elif self.state == SUCCESS:
            pen = QPen(GREEN, 2.8); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            path = QPainterPath(QPointF(cx - 7, cy)); path.lineTo(cx - 2, cy + 5); path.lineTo(cx + 7, cy - 6)
            p.drawPath(path)
        else:
            p.setPen(Qt.NoPen); p.setBrush(AMBER)
            p.drawEllipse(QPointF(cx, cy), 9, 9)
            p.setPen(QColor(30, 30, 30)); p.setFont(QFont(self.font().family(), 11, QFont.Bold))
            p.drawText(QRectF(cx - 9, cy - 9, 18, 18), Qt.AlignCenter, "!")

    def _bars(self, p, x0, x1, cy, now):
        step = (x1 - x0) / N_BARS
        p.setPen(Qt.NoPen)
        for i in range(N_BARS):
            if self.state == RECORDING:
                v, a = self.levels[i], 215
            elif self.state == PROCESSING:
                v, a = 0.12 + 0.10 * math.sin(now * 5 + i * 0.55), 120
            else:
                v, a = 0.0, 70
            h = 3 + v * H * 0.55
            p.setBrush(QColor(255, 255, 255, a))
            p.drawRoundedRect(QRectF(x0 + i * step, cy - h / 2, 3, h), 1.5, 1.5)


class SettingsDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VoxPop Settings")
        self.setMinimumWidth(460)
        cfg = config.load()
        self.url = QLineEdit(cfg["api_url"])
        self.key = QLineEdit(cfg["shortcut"])
        self.err = QLabel("")
        self.err.setStyleSheet("color:#c0392b")
        form = QFormLayout()
        form.addRow("Transcription API URL", self.url)
        form.addRow("Global shortcut", self.key)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form); lay.addWidget(self.err); lay.addWidget(box)

    def _save(self):
        url, key = self.url.text().strip(), self.key.text().strip()
        if not url.startswith(("http://", "https://")):
            self.err.setText("URL must start with http:// or https://")
            return
        try:
            config.to_gnome_accel(key)
            config.save({"api_url": url, "shortcut": key})
            config.apply_shortcut(key)
        except Exception as e:  # noqa: BLE001
            self.err.setText(f"Could not apply shortcut: {e}")
            return
        self.accept()
