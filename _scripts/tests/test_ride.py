"""Every course must have the Ride look and a place on a line."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "_scripts"))
import add_ride  # noqa: E402

PAGES = sorted((ROOT / "courses").glob("*/index.html"))
LINES = add_ride.lines()


class Ride(unittest.TestCase):
    def test_six_lines_without_repeats(self):
        ids = [i for group in LINES for i in group]
        self.assertEqual(len(LINES), 6)
        self.assertEqual(len(ids), len(set(ids)))

    def test_course_pages_use_ride_on_the_right_line(self):
        self.assertTrue(PAGES)
        for page in PAGES:
            html, cid = page.read_text(encoding="utf-8"), page.parent.name
            with self.subTest(course=cid):
                group = next((n for n, g in enumerate(LINES) if cid in g), None)
                self.assertIsNotNone(group, "not listed in LINES in ride.js")
                self.assertIn(f'<html lang="en" data-line="{group}">', html)
                self.assertEqual(html.count('href="../../ride.css"'), 1)
                self.assertEqual(html.count('src="../../ride.js"'), 1)

    def test_homepage_courses_are_on_a_line(self):
        home = (ROOT / "index.html").read_text(encoding="utf-8")
        block = home[home.index("const COURSES"):home.index("];", home.index("const COURSES"))]
        ids = re.findall(r"\bid:\s*'([^']+)'", block)
        self.assertTrue(ids)
        self.assertEqual([i for i in ids if not any(i in g for g in LINES)], [])

    def test_title_block_is_not_inside_a_hidden_element(self):
        # 19 pages keep the title inside .course-icon-wrap, so it must never be hidden outright.
        css = (ROOT / "ride.css").read_text(encoding="utf-8")
        for selectors in re.findall(r"([^{}]*)\{display:none", css):
            self.assertIsNone(re.search(r"\.course-icon-wrap(?!:not\(:has)", selectors), selectors)

    def test_add_ride_twice_changes_nothing(self):
        once = add_ride.add_ride('<html lang="en"><head></head><body></body></html>', 2)
        self.assertIn('data-line="2"', once)
        self.assertEqual(add_ride.add_ride(once, 2), once)


if __name__ == "__main__":
    unittest.main()
