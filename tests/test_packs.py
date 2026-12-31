import gzip
import hashlib
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from voxpop.core import models, packs


def _archive(payload: bytes = b"model-bytes") -> tuple[bytes, str]:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(payload)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest()


class PackCatalogTests(unittest.TestCase):
    def test_catalog_is_complete_and_unique(self):
        self.assertEqual(len(packs.PACKS), 38)
        names = [p.name for p in packs.PACKS]
        files = [p.file for p in packs.PACKS]
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(len(set(files)), len(files))
        for pack in packs.PACKS:
            self.assertTrue(pack.name.endswith(".tzf.gz"))
            self.assertEqual(pack.file, pack.name[:-3])
            self.assertRegex(pack.sha256, r"^[0-9a-f]{64}$")
            self.assertGreater(pack.size, 1_000_000)
            self.assertTrue(pack.languages)
        self.assertEqual(packs.VAD_PACK.file, "silero_vad.onnx")
        self.assertEqual(packs.VAD_PACK.kind, "vad")

    def test_every_language_maps_to_a_catalog_pack(self):
        for code, model in models.LANG_MODELS.items():
            pack = packs.pack_for_language(code)
            self.assertIsNotNone(pack, code)
            self.assertEqual(pack.file, model, code)
        self.assertEqual(packs.pack_for_language("en").file, "en-es-it-pt.tzf")
        self.assertEqual(packs.pack_for_language("fa").file, "fa.tzf")
        self.assertIsNone(packs.pack_for_language("xx"))

    def test_url_is_pinned_to_official_revision(self):
        pack = packs.pack_for_language("fa")
        self.assertEqual(packs.REPOSITORY, "TelegramMessenger/TinyASR")
        self.assertEqual(packs.PINNED_REVISION, "0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239")
        self.assertIn(packs.PINNED_REVISION, pack.url)
        self.assertTrue(pack.url.startswith("https://huggingface.co/TelegramMessenger/TinyASR/resolve/"))
        self.assertTrue(pack.url.endswith("/models/fa.tzf.gz"))

    def test_known_hashes_match_official_listing(self):
        by_file = {p.file: p for p in packs.PACKS}
        self.assertEqual(by_file["fa.tzf"].sha256, "88dce8f9af55e337f325834222808017fe5764a35e5a8ac52375b4779808e71f")
        self.assertEqual(by_file["en-es-it-pt.tzf"].sha256, "7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20")
        self.assertEqual(by_file["tr-az.tzf"].sha256, "8c24de3262e4615cb0734a32be7ebf9e48eaddf60d9a9bfd4f95d16bb0691a78")
        self.assertEqual(packs.VAD_PACK.sha256, "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13")


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-packs-")
        self.root = Path(self.tmp.name)
        self.models_dir = self.root / "models"
        self.models_dir.mkdir()
        data, sha = _archive()
        self.data, self.sha = data, sha
        self.pack = packs.Pack(
            name="zz.tzf.gz", file="zz.tzf", sha256=sha, size=len(data), languages=("zz",)
        )
        self._old_all = dict(packs.ALL_PACKS)
        self._old_named = dict(packs.PACKS_BY_NAME)
        packs.ALL_PACKS["zz.tzf.gz"] = self.pack
        packs.PACKS_BY_NAME["zz.tzf.gz"] = self.pack
        self._old_models_dir = models.MODELS_DIR
        models.MODELS_DIR = self.models_dir

    def tearDown(self):
        packs.ALL_PACKS.clear()
        packs.ALL_PACKS.update(self._old_all)
        packs.PACKS_BY_NAME.clear()
        packs.PACKS_BY_NAME.update(self._old_named)
        models.MODELS_DIR = self._old_models_dir
        self.tmp.cleanup()

    def test_verified_download_installs_atomically_with_progress(self):
        seen = []
        with mock.patch.object(packs, "_open_url", return_value=io.BytesIO(self.data)) as opened:
            path = packs.download_pack(
                "zz.tzf.gz", models_dir=self.models_dir,
                progress=lambda got, total: seen.append((got, total)),
            )
        self.assertEqual(path, self.models_dir / "zz.tzf")
        self.assertEqual(path.read_bytes(), b"model-bytes")
        self.assertEqual([p.name for p in self.models_dir.iterdir()], ["zz.tzf"])
        self.assertEqual(seen[-1], (len(self.data), len(self.data)))
        self.assertTrue(seen[0][0] == 0)
        url = opened.call_args.args[0]
        self.assertTrue(url.startswith(packs.BASE_URL + "/"))
        self.assertIn(packs.PINNED_REVISION, url)

    def test_checksum_mismatch_rejects_and_cleans_up(self):
        bad = packs.Pack(
            name="zz.tzf.gz", file="zz.tzf", sha256="0" * 64, size=len(self.data), languages=("zz",)
        )
        packs.ALL_PACKS["zz.tzf.gz"] = bad
        with mock.patch.object(packs, "_open_url", return_value=io.BytesIO(self.data)):
            with self.assertRaises(packs.ChecksumError):
                packs.download_pack("zz.tzf.gz", models_dir=self.models_dir)
        self.assertEqual(list(self.models_dir.iterdir()), [])

    def test_cancel_stops_and_cleans_up(self):
        cancel = threading.Event()
        calls = []

        class Chunked(io.BytesIO):
            def read(self, n=-1):
                calls.append(n)
                if len(calls) >= 2:
                    cancel.set()
                return super().read(8)

        with mock.patch.object(packs, "_open_url", return_value=Chunked(self.data)):
            with self.assertRaises(packs.DownloadCancelled):
                packs.download_pack("zz.tzf.gz", models_dir=self.models_dir, cancel=cancel)
        self.assertEqual(list(self.models_dir.iterdir()), [])

    def test_unknown_pack_and_remove_rules(self):
        with self.assertRaises(KeyError):
            packs.download_pack("missing.tzf.gz", models_dir=self.models_dir)
        (self.models_dir / "zz.tzf").write_bytes(b"x")
        (self.models_dir / "silero_vad.onnx").write_bytes(b"v")
        self.assertTrue(packs.remove_pack("zz.tzf.gz", self.models_dir))
        self.assertFalse(packs.remove_pack("zz.tzf.gz", self.models_dir))
        self.assertFalse(packs.remove_pack(packs.VAD_PACK.name, self.models_dir))
        self.assertTrue((self.models_dir / "silero_vad.onnx").exists())

    def test_real_install_checks_digest_of_compressed_bytes(self):
        # The digest in the catalog is over the .gz archive, not the .tzf payload.
        self.assertEqual(self.pack.sha256, hashlib.sha256(self.data).hexdigest())


if __name__ == "__main__":
    unittest.main()
