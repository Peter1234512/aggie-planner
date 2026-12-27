"""The README's video link opens a page of the app, not the file: the file's own address fails for a first-time visitor."""
import re
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class VideoTest(unittest.TestCase):
    def test_the_page_shows_the_video(self):
        at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
        at.switch_page("app_pages/video.py").run()
        self.assertFalse(at.exception)
        self.assertEqual([t.value for t in at.title], ["Watch the video"])
        self.assertRegex(at.get("video")[0].proto.url, r"\.mp4$")

    def test_the_readme_links_to_the_page(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(text.count('href="https://aggie-course-planner.streamlit.app/video"'), 2)
        self.assertEqual(re.findall(r"streamlit\.app/~/\+/\S*", text), [])
        self.assertRegex((ROOT / "streamlit_app.py").read_text(encoding="utf-8"), r'"app_pages/video\.py".*url_path="video", visibility="hidden"')


if __name__ == "__main__":
    unittest.main()
