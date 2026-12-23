"""Course days and topic pills must work without a mouse (design review, 2026-12-23)."""
import re
import unittest
from pathlib import Path

PAGES = sorted((Path(__file__).resolve().parents[2] / "courses").glob("*/index.html"))


class KeyboardAccess(unittest.TestCase):
    def test_pages_found(self):
        self.assertTrue(PAGES)

    def test_clickable_day_headers_and_pills_are_focusable(self):
        for page in PAGES:
            html = page.read_text(encoding="utf-8")
            tags = re.findall(r'<(?:div|span) class="day-(?:header|topic-pill)"[^>]*', html)
            with self.subTest(course=page.parent.name):
                self.assertTrue(tags)
                for tag in tags:
                    self.assertIn('role="button" tabindex="0"', tag)

    def test_key_handler_present(self):
        for page in PAGES:
            with self.subTest(course=page.parent.name):
                self.assertIn(".day-header,.day-topic-pill", page.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
