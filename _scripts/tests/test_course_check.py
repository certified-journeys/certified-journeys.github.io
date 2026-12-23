"""Run: python3 -m unittest discover -s _scripts/tests"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import course_check as cc

OLD = {"COURSE_ID": "x", "STORAGE_KEY": "cj_x_v1",
       "days": [{"title": "One", "tasks": ["a", {"text": "b", "url": "u"}, "c"]},
                {"title": "Two", "tasks": ["d"]}]}


class ProgressSafety(unittest.TestCase):
    def changed(self, edit):
        new = copy.deepcopy(OLD)
        edit(new)
        return cc.progress_errors(OLD, new)

    def test_safe_edits(self):
        self.assertEqual(self.changed(lambda n: None), [])
        self.assertEqual(self.changed(lambda n: n["days"][0]["tasks"].__setitem__(1, "b, reworded")), [])
        self.assertEqual(self.changed(lambda n: n["days"][0]["tasks"].append("new")), [])

    def test_unsafe_edits(self):
        self.assertTrue(self.changed(lambda n: n["days"][0]["tasks"].reverse()))
        self.assertTrue(self.changed(lambda n: n["days"][0]["tasks"].insert(0, "new")))
        self.assertTrue(self.changed(lambda n: n["days"][0]["tasks"].pop()))
        self.assertTrue(self.changed(lambda n: n["days"].pop()))
        self.assertTrue(self.changed(lambda n: n.update(STORAGE_KEY="cj_x_v2")))


class Parsing(unittest.TestCase):
    def test_packages(self):
        src = "%pip install -q 'pydantic>=2.0' fastapi \\\n  httpx\n!pip install prefect==3.* # note\nprint('pip install no')"
        self.assertEqual(cc.find_packages(src), {"pydantic>=2.0", "fastapi", "httpx", "prefect==3.*"})

    def test_model_ids(self):
        found = cc.MODEL_RE.findall("claude-api-certified uses claude-haiku-4-5 and gpt-3.5-turbo")
        self.assertEqual(found, ["claude-haiku-4-5", "gpt-3.5-turbo"])

    def test_notebook_syntax(self):
        def errors(source):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "n.ipynb"
                path.write_text(json.dumps({"cells": [{"cell_type": "code", "source": source}]}))
                return cc.notebook_errors(path)
        self.assertEqual(errors("!pip install a \\\n  b\nif x:\n    !ls\nawait f()"), [])
        self.assertEqual(errors("%%bash\nls -la"), [])
        self.assertTrue(errors("def f(:\n  pass"))


class Courses(unittest.TestCase):
    def test_every_course_page_is_readable(self):
        courses = cc.course_ids()
        pages = [(cc.ROOT / "courses" / c / "index.html").read_text(encoding="utf-8") for c in courses]
        for course, page in zip(courses, cc.read_pages(pages), strict=True):
            with self.subTest(course):
                self.assertTrue(page.get("data", {}).get("days"), page.get("error"))

    def test_broken_page_is_reported_not_fatal(self):
        good = "<script>const COURSE_ID='x';const days=[];let state={};</script>"
        bad = good.replace("days=[]", "days=[")
        result = cc.read_pages([bad, good])
        self.assertIn("SyntaxError", result[0]["error"])
        self.assertEqual(result[1]["data"]["COURSE_ID"], "x")

    def test_stamp_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            cc.stamp("x", "current", "ok", root=Path(d), today="2026-01-02")
            self.assertEqual(cc.load_status(Path(d))["x"]["last_verified"], "2026-01-02")


if __name__ == "__main__":
    unittest.main()
