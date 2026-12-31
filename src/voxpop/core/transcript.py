"""Pure text assembly and streaming transcript state for TinyASR events."""
from __future__ import annotations

_NO_SPACE_BEFORE = set(".,!?:;،؛؟۔…)]}»”’")
_NO_SPACE_AFTER = set("([{«“‘")


def _word_text(w) -> str:
    if isinstance(w, str):
        return w.strip()
    if isinstance(w, dict):
        return str(w.get("text", "")).strip()
    return str(w).strip()


def _word_texts(words) -> list[str]:
    if not words:
        return []
    return [t for t in (_word_text(w) for w in words) if t]


def join_words(words) -> str:
    """Join TinyASR words with sensible spacing for Latin and Persian text.

    `words` may be a list of strings or word dicts ({"text": ...}).
    """
    out = ""
    for text in _word_texts(words):
        if not out:
            out = text
            continue
        if text[0] in _NO_SPACE_BEFORE or out[-1] in _NO_SPACE_AFTER:
            out += text
        else:
            out += " " + text
    return out


class TranscriptState:
    """Tracks finalized words and tentative partial words across TinyASR events.

    `apply()` returns {"commit": delta_text, "preedit": preedit_text}. The commit
    delta is the newly finalized suffix of the transcript; preedit is the
    tentative suffix after the finalized text (including any joining space).
    """

    def __init__(self):
        self.committed: list[str] = []
        self.partial_open: list[str] = []
        self.partial_tail: list[str] = []
        self._committed_text = ""

    def reset(self) -> None:
        self.committed = []
        self.partial_open = []
        self.partial_tail = []
        self._committed_text = ""

    def _partial_words(self) -> list[str]:
        return self.partial_open + self.partial_tail

    @property
    def text(self) -> str:
        return self._committed_text

    @property
    def total_text(self) -> str:
        return join_words(self.committed + self._partial_words())

    @property
    def preedit(self) -> str:
        return self.total_text[len(self._committed_text):]

    def _consume_partial_prefix(self, committed_words: list[str]) -> None:
        """Drop words from the current partial that were just finalized.

        TinyASR usually sends a fresh `partial` event right after `commit` in the
        same batch; if it does not, keep only the unfinalized remainder.
        """
        partial = self.partial_open + self.partial_tail
        if not partial:
            return
        if not committed_words:
            return

        def key(w: str) -> str:
            return w[:-3] if w.endswith("...") else w

        common = 0
        limit = min(len(partial), len(committed_words))
        while common < limit and key(partial[common]) == key(committed_words[common]):
            common += 1
        if common == 0:
            # The partial no longer matches the finalized words: discard it so
            # stale tentative text never lingers as preedit.
            self.partial_open, self.partial_tail = [], []
        else:
            self.partial_open = partial[common:]
            self.partial_tail = []

    def _apply_events(self, events) -> None:
        for ev in events or []:
            if not isinstance(ev, dict):
                continue
            kind = ev.get("type")
            if kind == "commit":
                words = _word_texts(ev.get("words") or [])
                if words:
                    self.committed.extend(words)
                    self._consume_partial_prefix(words)
            elif kind == "partial":
                self.partial_open = _word_texts(ev.get("open") or [])
                self.partial_tail = _word_texts(ev.get("tail") or [])
            elif kind in ("eou", "replace"):
                # We do not enable tinypar, so `replace` is not expected. Never
                # rewrite already committed text; ignore it if it shows up.
                continue

    def apply(self, events) -> dict:
        self._apply_events(events)
        new_committed = join_words(self.committed)
        if new_committed.startswith(self._committed_text):
            commit_delta = new_committed[len(self._committed_text):]
        else:
            commit_delta = new_committed
        self._committed_text = new_committed
        total = join_words(self.committed + self._partial_words())
        preedit = total[len(new_committed):]
        return {"commit": commit_delta, "preedit": preedit}

    def finish(self) -> dict:
        """Safety-commit any remaining partial words at the end of a session."""
        partial = self._partial_words()
        if partial:
            self.committed.extend(partial)
            self.partial_open, self.partial_tail = [], []
        new_committed = join_words(self.committed)
        if new_committed.startswith(self._committed_text):
            commit_delta = new_committed[len(self._committed_text):]
        else:
            commit_delta = new_committed
        self._committed_text = new_committed
        return {"commit": commit_delta, "preedit": ""}

    def apply_finish(self, events) -> dict:
        """Apply events returned by FINISH, then safety-commit partial words.

        TinyASR's FINISH may send an empty `partial` when the recording stops
        mid-sentence. That must not erase tentative words the user already saw;
        keep the previous partial (or take the refined non-empty one) and commit
        it. Finalized `commit` events are appended first, in order.
        """
        for ev in events or []:
            if not isinstance(ev, dict):
                continue
            kind = ev.get("type")
            if kind == "commit":
                words = _word_texts(ev.get("words") or [])
                if words:
                    self.committed.extend(words)
                    self._consume_partial_prefix(words)
            elif kind == "partial":
                open_words = _word_texts(ev.get("open") or [])
                tail_words = _word_texts(ev.get("tail") or [])
                words = open_words + tail_words
                if words:
                    self.partial_open, self.partial_tail = words, []
                # An empty partial during finish is ignored (see docstring).
            # eou/replace ignored as usual
        return self.finish()
