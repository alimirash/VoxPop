import os
import re
import stat
import tempfile
import unittest
from pathlib import Path

import voxpop
from voxpop.core import config, models

ROOT = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_single_source(self):
        version = voxpop.__version__
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('dynamic = ["version"]', pyproject)
        self.assertNotIn('\nversion = "', pyproject)
        self.assertIn('version = {attr = "voxpop.__version__"}', pyproject)
        iss = (ROOT / "packaging/windows/voxpop.iss").read_text(encoding="utf-8")
        fallback = re.search(r'#define MyAppVersion "([^"]+)"', iss)
        self.assertIsNotNone(fallback)
        self.assertEqual(fallback.group(1), version)
        backend = (ROOT / "src/voxpop/ui/backend.py").read_text(encoding="utf-8")
        self.assertIn("from .. import __version__ as APP_VERSION", backend)


class ConfigSaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-config-")
        root = Path(self.tmp.name)
        self._old = (config.CONFIG_DIR, config.CONFIG_FILE)
        config.CONFIG_DIR = root / "cfg"
        config.CONFIG_FILE = config.CONFIG_DIR / "config.json"

    def tearDown(self):
        config.CONFIG_DIR, config.CONFIG_FILE = self._old
        self.tmp.cleanup()

    def test_save_merges_defaults_for_partial_dict(self):
        config.save({"shortcut": "Super+Space"})
        loaded = config.load()
        self.assertEqual(loaded["shortcut"], "Super+Space")
        self.assertEqual(loaded["theme"], config.DEFAULTS["theme"])
        self.assertEqual(loaded["api_url"], config.DEFAULTS["api_url"])


@unittest.skipIf(os.name == "nt", "POSIX file modes only")
class EnvPermissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="voxpop-env-")
        root = Path(self.tmp.name)
        self._old = models.ENV_FILE
        models.ENV_FILE = root / "env"
        self.root = root

    def tearDown(self):
        models.ENV_FILE = self._old
        self.tmp.cleanup()

    def test_set_language_restricts_env_file_to_owner(self):
        models.ENV_FILE.write_text("VOXPOP_API_KEY=secret\n", encoding="utf-8")
        os.chmod(models.ENV_FILE, 0o644)
        models.set_language("en")
        mode = stat.S_IMODE(models.ENV_FILE.stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertIn("VOXPOP_API_KEY=secret", models.ENV_FILE.read_text(encoding="utf-8"))

    def test_new_env_file_is_owner_only(self):
        models.set_language("fa")
        mode = stat.S_IMODE(models.ENV_FILE.stat().st_mode)
        self.assertEqual(mode, 0o600)


class RepositoryHygieneTests(unittest.TestCase):
    def test_bundle_excludes_internal_plans(self):
        pack = (ROOT / "packaging/linux/pack.sh").read_text(encoding="utf-8")
        self.assertIn('rm -rf "$DEST/docs/superpowers"', pack)
        self.assertFalse((ROOT / "docs/superpowers").exists())


if __name__ == "__main__":
    unittest.main()
