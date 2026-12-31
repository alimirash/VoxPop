import unittest

from voxpop.ui import theme


class ThemeTests(unittest.TestCase):
    def test_both_themes_pass_wcag_aa_for_every_used_pair(self):
        for tokens in (theme.LIGHT, theme.DARK):
            rows = theme.contrast_report(tokens)
            failures = [r for r in rows if not r["pass"]]
            self.assertEqual(failures, [], tokens["name"])
            self.assertGreaterEqual(min(r["ratio"] for r in rows), 4.5, tokens["name"])
            self.assertGreaterEqual(len(rows), 30)

    def test_light_and_dark_define_the_same_explicit_tokens(self):
        self.assertEqual(set(theme.LIGHT), set(theme.DARK))
        for key in theme.LIGHT:
            self.assertRegex(theme.LIGHT[key], r"^(light|dark|true|false|#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?)$", key)

    def test_theme_for_returns_independent_copy(self):
        light = theme.theme_for(False)
        light["accent"] = "#000000"
        self.assertNotEqual(theme.LIGHT["accent"], "#000000")
        self.assertEqual(theme.theme_for(True)["name"], "dark")
        self.assertTrue(theme.theme_for(True)["isDark"] == "true")

    def test_contrast_ratio_extremes_and_alpha_flattening(self):
        self.assertAlmostEqual(theme.contrast_ratio("#000000", "#FFFFFF"), 21.0, places=2)
        self.assertAlmostEqual(theme.contrast_ratio("#FFFFFF", "#000000"), 21.0, places=2)
        self.assertAlmostEqual(theme.contrast_ratio("#777777", "#777777"), 1.0, places=2)
        # A translucent white over black is mid-grey, not white.
        self.assertLess(theme.contrast_ratio("#FFFFFF", "#80FFFFFF", "#000000"), 5.0)


if __name__ == "__main__":
    unittest.main()
