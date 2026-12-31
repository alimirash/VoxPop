import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "voxpop" / "ui" / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


class AssetTests(unittest.TestCase):
    def test_brand_svg_assets_exist_and_use_palette(self):
        for name in ("voxpop-icon.svg", "voxpop-symbolic.svg", "voxpop-wordmark.svg"):
            text = (ASSETS / name).read_text(encoding="utf-8")
            self.assertTrue(text.lstrip().startswith("<svg"), name)
            self.assertIn("<title>VoxPop</title>", text, name)
        icon = (ASSETS / "voxpop-icon.svg").read_text(encoding="utf-8")
        self.assertIn("#29C9A5", icon)
        self.assertIn("#171923", icon)
        self.assertIn("#343B4A", icon)

    def test_png_icons_have_expected_dimensions(self):
        for size in SIZES:
            path = ASSETS / "png" / f"voxpop-{size}.png"
            self.assertTrue(path.is_file(), path)
            data = path.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", path)
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual((width, height), (size, size), path)

    def test_windows_icon_archive_and_packaging_references(self):
        ico = (ROOT / "packaging" / "windows" / "voxpop.ico").read_bytes()
        reserved, kind, count = struct.unpack("<HHH", ico[:6])
        self.assertEqual((reserved, kind), (0, 1))
        self.assertGreaterEqual(count, 7)

        spec = (ROOT / "packaging" / "windows" / "voxpop.spec").read_text(encoding="utf-8")
        self.assertIn("voxpop/ui/assets", spec)
        self.assertIn("voxpop.ico", spec)

        iss = (ROOT / "packaging" / "windows" / "voxpop.iss").read_text(encoding="utf-8")
        self.assertIn("SetupIconFile=voxpop.ico", iss)

        install = (ROOT / "packaging" / "linux" / "install.sh").read_text(encoding="utf-8")
        self.assertIn("Icon=voxpop", install)
        self.assertIn("assets/voxpop-icon.svg", install)
        self.assertRegex(install, re.escape("assets/png/voxpop-${size}.png"))

        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("assets/*.svg", pyproject)
        self.assertIn("assets/png/*.png", pyproject)

    def test_gnome_overlay_stylesheet_uses_new_identity(self):
        css = (ROOT / "extension" / "stylesheet.css").read_text(encoding="utf-8")
        self.assertIn("#29C9A5", css)
        self.assertIn("rgba(34, 38, 51", css)
        self.assertIn("#343B4A", css)
        self.assertNotIn("gradient", css)


if __name__ == "__main__":
    unittest.main()
