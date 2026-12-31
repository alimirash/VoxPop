import gzip
import tempfile
import unittest
from pathlib import Path

from voxpop.core import models


class ModelsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vt-models-")
        self.root = Path(self.tmp.name)
        self.models_dir = self.root / "models"
        self.models_dir.mkdir()
        self.env_file = self.root / "env"
        self._old_models_dir, self._old_env_file = models.MODELS_DIR, models.ENV_FILE
        models.MODELS_DIR = self.models_dir
        models.ENV_FILE = self.env_file

    def tearDown(self):
        models.MODELS_DIR, models.ENV_FILE = self._old_models_dir, self._old_env_file
        self.tmp.cleanup()

    def test_installed_maps_languages_and_unknown_stems(self):
        (self.models_dir / "fa.tzf").write_bytes(b"fa")
        (self.models_dir / "en-es-it-pt.tzf").write_bytes(b"en")
        (self.models_dir / "xx.tzf").write_bytes(b"xx")
        (self.models_dir / "silero_vad.onnx").write_bytes(b"vad")
        (self.models_dir / "notes.txt").write_text("ignore")
        self.assertEqual(models.installed(), {
            "en-es-it-pt.tzf": ["en", "es", "it", "pt"],
            "fa.tzf": ["fa"],
            "xx.tzf": ["xx"],
        })

    def test_installed_missing_dir_is_empty(self):
        models.MODELS_DIR = self.root / "missing"
        self.assertEqual(models.installed(), {})

    def test_add_tzf_copies_atomically(self):
        src = self.root / "de.tzf"
        src.write_bytes(b"new-model")
        dst = models.add(src)
        self.assertEqual(dst, self.models_dir / "de.tzf")
        self.assertEqual(dst.read_bytes(), b"new-model")
        self.assertEqual([p.name for p in self.models_dir.iterdir()], ["de.tzf"])

    def test_add_tzf_gz_decompresses(self):
        src = self.root / "fr.tzf.gz"
        with gzip.open(src, "wb") as f:
            f.write(b"french-model")
        dst = models.add(src)
        self.assertEqual(dst.name, "fr.tzf")
        self.assertEqual(dst.read_bytes(), b"french-model")
        self.assertEqual([p.name for p in self.models_dir.iterdir()], ["fr.tzf"])

    def test_add_rejects_bad_extension_missing_file_and_bad_gzip(self):
        bad = self.root / "x.bin"
        bad.write_bytes(b"x")
        with self.assertRaises(ValueError):
            models.add(bad)
        with self.assertRaises(FileNotFoundError):
            models.add(self.root / "missing.tzf")
        broken = self.root / "broken.tzf.gz"
        broken.write_bytes(b"not-gzip")
        with self.assertRaises(Exception):
            models.add(broken)
        self.assertEqual(list(self.models_dir.iterdir()), [])

    def test_remove_model_only_tzf(self):
        (self.models_dir / "fa.tzf").write_bytes(b"fa")
        (self.models_dir / "silero_vad.onnx").write_bytes(b"vad")
        (self.root / "outside.tzf").write_bytes(b"keep")
        self.assertTrue(models.remove("fa.tzf"))
        self.assertFalse(models.remove("fa.tzf"))
        self.assertFalse(models.remove("silero_vad.onnx"))
        self.assertFalse(models.remove("../outside.tzf"))
        self.assertEqual([p.name for p in self.models_dir.iterdir()], ["silero_vad.onnx"])
        self.assertTrue((self.root / "outside.tzf").exists())

    def test_language_get_set_preserves_other_lines(self):
        self.env_file.write_text(
            "# keep this comment\n"
            "VOXPOP_API_KEY=secret=value\n"
            "VOXPOP_LANGUAGE=fa\n"
            "\n"
            "VOXPOP_MODEL=whisper-1\n",
            encoding="utf-8",
        )
        self.assertEqual(models.get_language(), "fa")
        models.set_language("EN")
        self.assertEqual(models.get_language(), "en")
        self.assertEqual(
            self.env_file.read_text(encoding="utf-8"),
            "# keep this comment\n"
            "VOXPOP_API_KEY=secret=value\n"
            "VOXPOP_LANGUAGE=en\n"
            "\n"
            "VOXPOP_MODEL=whisper-1\n",
        )

    def test_language_default_and_append(self):
        self.assertEqual(models.get_language(), "fa")
        self.env_file.write_text("VOXPOP_API_KEY=secret\n", encoding="utf-8")
        models.set_language("fa")
        self.assertEqual(models.get_language(), "fa")
        self.assertEqual(
            self.env_file.read_text(encoding="utf-8"),
            "VOXPOP_API_KEY=secret\nVOXPOP_LANGUAGE=fa\n",
        )
        with self.assertRaises(ValueError):
            models.set_language("  ")


if __name__ == "__main__":
    unittest.main()
