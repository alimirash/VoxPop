import unittest
from pathlib import Path

from voxpop.asr.tinyasr import model_for_language
from voxpop.core.transcript import TranscriptState, join_words


class JoinWordsTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(join_words([]), "")
        self.assertEqual(join_words(None), "")

    def test_latin_spacing(self):
        self.assertEqual(join_words(["Hello", "world"]), "Hello world")
        self.assertEqual(join_words([{"text": "Hello"}, {"text": "world"}]), "Hello world")

    def test_persian_spacing(self):
        words = [{"text": "اونجا"}, {"text": "بود"}, {"text": "و"}, {"text": "من"}, {"text": "رفتم"}]
        self.assertEqual(join_words(words), "اونجا بود و من رفتم")

    def test_punctuation_attaches(self):
        self.assertEqual(join_words(["Hello", ",", "world", "!"]), "Hello, world!")
        self.assertEqual(join_words(["done", "."]), "done.")
        self.assertEqual(join_words(["چطوری", "؟"]), "چطوری؟")
        self.assertEqual(join_words(["یک", "،", "دو"]), "یک، دو")
        self.assertEqual(join_words(["(", "yes", ")"]), "(yes)")

    def test_skips_empty_and_strips(self):
        self.assertEqual(join_words(["  hi ", "", {"text": " "}, {"text": "there"}]), "hi there")


class TranscriptStateTests(unittest.TestCase):
    def test_commit_and_partial_order(self):
        st = TranscriptState()
        upd = st.apply([
            {"type": "partial", "open": [{"text": "Hello"}], "tail": [{"text": "there"}]},
        ])
        self.assertEqual(upd, {"commit": "", "preedit": "Hello there"})

        # Same batch: commit one word, then a new partial replaces the preedit.
        upd = st.apply([
            {"type": "commit", "words": [{"text": "Hello"}]},
            {"type": "partial", "open": [{"text": "there"}], "tail": []},
        ])
        self.assertEqual(upd, {"commit": "Hello", "preedit": " there"})
        self.assertEqual(st.text, "Hello")
        self.assertEqual(st.total_text, "Hello there")

    def test_preedit_replacement(self):
        st = TranscriptState()
        st.apply([{"type": "partial", "open": [{"text": "Hel"}], "tail": []}])
        upd = st.apply([{"type": "partial", "open": [], "tail": [{"text": "Hello"}, {"text": "world"}]}])
        self.assertEqual(upd, {"commit": "", "preedit": "Hello world"})

    def test_commit_delta_with_punctuation(self):
        st = TranscriptState()
        u1 = st.apply([
            {"type": "commit", "words": [{"text": "Hello"}]},
            {"type": "partial", "open": [], "tail": [{"text": ","}, {"text": "world"}]},
        ])
        self.assertEqual(u1["commit"], "Hello")
        self.assertEqual(u1["preedit"], ", world")
        u2 = st.apply([{"type": "commit", "words": [{"text": ","}, {"text": "world"}]}])
        self.assertEqual(u2, {"commit": ", world", "preedit": ""})
        self.assertEqual(st.text, "Hello, world")

    def test_finish_safety_commits_partial(self):
        st = TranscriptState()
        st.apply([
            {"type": "commit", "words": [{"text": "Hello"}]},
            {"type": "partial", "open": [], "tail": [{"text": "world"}]},
        ])
        upd = st.finish()
        self.assertEqual(upd, {"commit": " world", "preedit": ""})
        self.assertEqual(st.text, "Hello world")
        self.assertEqual(st.finish(), {"commit": "", "preedit": ""})

    def test_apply_finish_keeps_partial_on_empty_partial_event(self):
        st = TranscriptState()
        st.apply([{"type": "partial", "open": [{"text": "Signal"}, {"text": "wipes"}], "tail": []}])
        upd = st.apply_finish([{"type": "partial", "open": [], "tail": []}])
        self.assertEqual(upd, {"commit": "Signal wipes", "preedit": ""})
        self.assertEqual(st.text, "Signal wipes")

    def test_apply_finish_takes_refined_partial_and_commits(self):
        st = TranscriptState()
        st.apply([{"type": "commit", "words": [{"text": "Hello"}]},
                  {"type": "partial", "open": [], "tail": [{"text": "wor"}]}])
        upd = st.apply_finish([
            {"type": "partial", "open": [], "tail": [{"text": "world"}]},
            {"type": "partial", "open": [], "tail": []},
        ])
        self.assertEqual(upd, {"commit": " world", "preedit": ""})
        self.assertEqual(st.text, "Hello world")

    def test_no_double_space_after_commit(self):
        st = TranscriptState()
        st.apply([
            {"type": "commit", "words": [{"text": "He said"}, {"text": "hi"}]},
        ])
        self.assertEqual(st.text, "He said hi")

    def test_replace_is_ignored(self):
        st = TranscriptState()
        st.apply([{"type": "commit", "words": [{"text": "A"}, {"text": "B"}]}])
        upd = st.apply([{"type": "replace", "words": [{"text": "C"}]}])
        self.assertEqual(upd["commit"], "")
        self.assertEqual(st.text, "A B")


class ModelMapTests(unittest.TestCase):
    def test_models(self):
        self.assertTrue(model_for_language("fa").endswith("fa.tzf"))
        self.assertTrue(model_for_language("en").endswith("en-es-it-pt.tzf"))
        self.assertEqual(Path(model_for_language("fa", "/tmp/models")),
                         Path("/tmp/models") / "fa.tzf")


if __name__ == "__main__":
    unittest.main()
