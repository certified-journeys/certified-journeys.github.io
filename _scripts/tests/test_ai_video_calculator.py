"""The AI video cost calculator: valid price data, correct sums, and new models without code changes."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COURSE = ROOT / "courses" / "ai-video-certified"
sys.path.insert(0, str(ROOT / "_scripts"))
import ai_video_prices as prices  # noqa: E402

JOB = {"seconds": 60, "clip": 8, "tries": 2, "images": 10, "words": 150, "films": 1}
METERED = {"id": "a", "name": "A", "provider": "P", "kind": "video", "billing": {"type": "metered", "price": .08},
           "source": "official", "url": "https://example.com", "checked": "2026-12-28"}


@unittest.skipUnless(shutil.which("node"), "needs node")
class Sums(unittest.TestCase):
    def estimate(self, tool, **job):
        code = "const c=require(process.argv[1]);console.log(JSON.stringify(c.estimate(...JSON.parse(process.argv[2]))))"
        run = subprocess.run(["node", "-e", code, str(COURSE / "calculator.js"), json.dumps([{**JOB, **job}, {**METERED, **tool}])],
                             capture_output=True, text=True, check=True)
        return json.loads(run.stdout)

    def test_metered_counts_whole_clips_and_every_try(self):
        self.assertAlmostEqual(self.estimate({})["cost"], 8 * 8 * 2 * .08)          # 60 s needs eight 8-second clips

    def test_a_fee_per_clip_is_added(self):
        e = self.estimate({"billing": {"type": "metered", "price": .03, "perClip": .01}})
        self.assertAlmostEqual(e["cost"], 128 * .03 + 16 * .01)

    def test_longer_clips_are_split_at_the_tools_limit(self):
        self.assertEqual(self.estimate({"maxClip": 5})["clips"], 24)                 # twelve shots, two tries

    def test_plan_charges_whole_months(self):
        plan = {"billing": {"type": "plan", "price": 59, "credits": 1200, "perUnit": 7}}
        e = self.estimate(plan)
        self.assertEqual((e["cost"], e["months"]), (59, 1))                         # 896 credits fit in one month
        self.assertEqual(self.estimate(plan, films=2)["cost"], 118)

    def test_free_tool_costs_days_instead(self):
        e = self.estimate({"billing": {"type": "free", "perDay": 5}})
        self.assertEqual((e["cost"], e["days"]), (0, 4))                            # 16 clips at five a day

    def test_pictures_and_voice(self):
        self.assertAlmostEqual(self.estimate({"kind": "image", "billing": {"type": "metered", "price": .01}})["cost"], .2)
        self.assertAlmostEqual(self.estimate({"kind": "voice", "billing": {"type": "metered", "price": .1}})["cost"], 150 * 6 / 1000 * .1)

    def test_every_listed_tool_gives_a_number(self):
        for tool in prices.load()["tools"]:
            with self.subTest(tool=tool["id"]):
                self.assertGreaterEqual(self.estimate(tool)["cost"], 0)


class PriceFile(unittest.TestCase):
    def test_file_is_valid(self):
        self.assertEqual(prices.problems(prices.load()), [])

    def test_mistakes_are_named(self):
        cases = {"price": {"billing": {"type": "metered", "price": "0.08"}}, "url": {"url": "example.com"}, "checked": {"checked": "yesterday"},
                 "kind": {"kind": "music"}, "billing": {"billing": {"type": "guess"}}, "source": {"source": "a friend"}}
        for word, change in cases.items():
            with self.subTest(field=word):
                found = prices.problems({"tools": [{**METERED, **change}]})
                self.assertEqual(len(found), 1, found)
                self.assertIn(word, found[0])
        self.assertIn("twice", prices.problems({"tools": [METERED, METERED]})[0])

    def test_add_then_update_one_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text('{"tools": []}')
            args = ["add", "New Model 3", "--provider", "Acme", "--url", "https://acme.example/pricing", "--file", str(path)]
            self.assertEqual(prices.main([*args, "--price", "0.05", "--max-clip", "12"]), 0)
            self.assertEqual(prices.main([*args, "--price", "0.04"]), 0)
            (tool,) = prices.load(path)["tools"]
            self.assertEqual((tool["id"], tool["billing"]["price"], tool["maxClip"]), ("new-model-3-acme", .04, 12))
            self.assertEqual(prices.main([*args, "--price", "-1"]), 1)
            self.assertEqual(prices.load(path)["tools"], [tool])                    # a bad entry is not saved

    def test_both_courses_link_the_calculator(self):
        self.assertIn('href="calculator.html"', (COURSE / "index.html").read_text(encoding="utf-8"))
        self.assertIn('href="../ai-video-certified/calculator.html"', (ROOT / "courses/ai-video-free-certified/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
