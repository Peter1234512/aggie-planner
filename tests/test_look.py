"""The app has one light look, like the original, whatever the device is set to."""
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THEME = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
CSS = (ROOT / "planner_app" / "theme.css").read_text(encoding="utf-8")


def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class LookTests(unittest.TestCase):
    def test_one_light_theme(self):
        # With a [theme.light] or [theme.dark] part, Streamlit follows the device and can turn dark.
        self.assertEqual(THEME["base"], "light")
        self.assertNotIn("light", THEME)
        self.assertNotIn("dark", THEME)
        self.assertNotIn("light-dark(", CSS)

    def test_original_page_and_card_colors(self):
        web = (ROOT / "web" / "app" / "globals.css").read_text(encoding="utf-8").lower()
        self.assertIn(f"background:{THEME['backgroundColor'].lower()}", web)
        self.assertEqual(THEME["secondaryBackgroundColor"], "#FFFFFF")

    def test_text_is_readable(self):
        for key in ("textColor", "linkColor", "grayTextColor", "redTextColor", "orangeTextColor", "yellowTextColor",
                    "blueTextColor", "greenTextColor", "violetTextColor"):
            for page in ("backgroundColor", "secondaryBackgroundColor"):
                self.assertGreaterEqual(contrast(THEME[key], THEME[page]), 4.5, f"{key} on {page}")

    def test_fonts_can_load(self):
        # Streamlit writes the family without quotes, so no word in it may start with a digit.
        for face in THEME["fontFaces"]:
            self.assertFalse(re.search(r"(^|\s)\d", face["family"]), face["family"])
            self.assertTrue((ROOT / face["url"].removeprefix("app/")).is_file(), face["url"])
        self.assertIn(f"font-family: {THEME['fontFaces'][1]['family']},", CSS)

    def test_main_button_in_the_banner_is_white_on_navy(self):
        # The banner colors its text blue, which made Download my sheet unreadable on its navy button.
        rule = r'st-key-page_banner button\[kind="primary"\][^{]*\{\s*color: #fff;'
        self.assertRegex(CSS, rule)

    def test_pictures_in_the_styles_exist(self):
        for path in re.findall(r'url\("app/(static/[^"]+)"\)', CSS):
            self.assertTrue((ROOT / path).is_file(), path)


if __name__ == "__main__":
    unittest.main()
