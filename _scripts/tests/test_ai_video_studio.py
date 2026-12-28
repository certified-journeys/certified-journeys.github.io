"""The AI video course's studio kit: spending limits, no double payment, and playable output.

Needs numpy, pillow, requests and imageio-ffmpeg (or ffmpeg on PATH); skipped without them.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
COURSE = ROOT / "courses" / "ai-video-certified"
sys.path.insert(0, str(COURSE))
try:
    import studio
    studio.ffmpeg_path()
    MISSING = None
except (ImportError, RuntimeError) as e:
    MISSING = str(e)


class NotebookCopies(unittest.TestCase):
    def test_every_notebook_carries_the_current_kit(self):
        kit = (COURSE / "studio.py").read_text(encoding="utf-8")
        books = sorted((COURSE / "notebooks").glob("*.ipynb"))
        self.assertEqual(len(books), 7)
        for nb in books:
            cells = ["".join(c["source"]) for c in json.loads(nb.read_text(encoding="utf-8"))["cells"]]
            copies = [c for c in cells if c.startswith("%%writefile studio.py\n")]
            self.assertEqual(copies, ["%%writefile studio.py\n" + kit.rstrip("\n")], nb.name)


@unittest.skipIf(MISSING, f"studio kit cannot run here: {MISSING}")
class Kit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def studio(self, **kw):
        return studio.Studio(day=2, cap=kw.pop("cap", 1.0), root=self.tmp.name, **kw)

    def live(self, **kw):
        s = self.studio(live=True, key="test-key", **kw)
        s.poll_seconds = 0
        return s

    # ---- sound
    def test_sparse_dialogue_still_reaches_the_target_loudness(self):
        s = self.studio()
        silent = Path(self.tmp.name) / "silent.mp4"
        studio.ff("-f", "lavfi", "-i", "color=navy:s=320x180:r=24", "-t", 40, "-preset", "ultrafast", "-pix_fmt", "yuv420p", silent)
        line = s.tone(2, "line")
        film = s.mix(silent, "sparse", voices=[(line, 1), (line, 30)], music=s.music(40), music_level=.05)
        loud = {label: (ok, detail) for label, ok, detail in s.check(film)}["loudness"]
        self.assertTrue(loud[0], loud[1])

    # ---- money
    def test_practice_mode_costs_nothing_and_never_calls_the_api(self):
        with mock.patch.object(studio.requests, "request", side_effect=AssertionError("network used")):
            s = self.studio()
            still = s.image("still", "a snail")
            clip = s.video("clip", "a snail walks", refs=[still], seconds=4)
        self.assertEqual(s.spent(), 0)
        self.assertEqual(studio.probe(clip)["size"], (1280, 720))

    def test_live_needs_a_key(self):
        with mock.patch.dict(studio.os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                self.studio(live=True)

    def test_a_request_over_the_day_cap_is_refused_before_it_is_sent(self):
        s = self.live(cap=0.30)
        with mock.patch.object(studio.requests, "request", side_effect=AssertionError("sent")):
            with self.assertRaises(studio.OverBudget):
                s.video("clip", "x", seconds=4)           # 4 s = $0.32
        self.assertEqual(s.spent(), 0)

    def test_course_cap_counts_other_days(self):
        self.live(cap=5)._log(key="k", name="n", kind="video", cost=99.9, status="completed")
        later = studio.Studio(day=3, cap=5, root=self.tmp.name, live=True, key="k")
        with self.assertRaises(studio.OverBudget):
            later.video("clip", "x", seconds=4)

    def test_input_video_is_billed_too(self):
        s = self.studio()
        grey = s.video("grey", "blocks", seconds=4)
        self.assertAlmostEqual(s.price(seconds=6, motion=grey), 0.80)

    def fake_api(self, create_status="queued", final="completed"):
        calls = []
        s = self.studio()
        mp4 = Path(s.video("source", "x", seconds=4)).read_bytes()

        def request(method, url, **kw):
            calls.append((method, url))
            r = mock.Mock(ok=True, status_code=200, content=mp4)
            r.json.return_value = {"id": "video_1", "status": create_status if method == "POST" else final,
                                   "error": {"message": "blocked"}}
            return r
        return calls, request

    def test_same_request_is_paid_once(self):
        calls, request = self.fake_api()
        s = self.live()
        with mock.patch.object(studio.requests, "request", side_effect=request):
            a = s.video("clip", "a snail", seconds=4)
            b = s.video("clip", "a snail", seconds=4)
        self.assertEqual(a, b)
        self.assertEqual(sum(m == "POST" for m, _ in calls), 1)
        self.assertAlmostEqual(s.spent(), 0.32)

    def test_interrupted_job_is_resumed_not_bought_again(self):
        calls, request = self.fake_api()

        def dies_while_polling(method, url, **kw):
            if method == "GET":
                raise KeyboardInterrupt
            return request(method, url, **kw)
        s = self.live()
        with mock.patch.object(studio.requests, "request", side_effect=dies_while_polling):
            with self.assertRaises(KeyboardInterrupt):
                s.video("clip", "a snail", seconds=4)
        with mock.patch.object(studio.requests, "request", side_effect=request):
            s2 = self.live()
            s2.video("clip", "a snail", seconds=4)
        self.assertEqual(sum(m == "POST" for m, _ in calls), 1)
        self.assertAlmostEqual(s2.spent(), 0.32)

    def test_failed_job_can_be_tried_again(self):
        calls, request = self.fake_api(final="failed")
        s = self.live()
        with mock.patch.object(studio.requests, "request", side_effect=request):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    s.video("clip", "a snail", seconds=4)
        self.assertEqual(sum(m == "POST" for m, _ in calls), 2)

    def test_practice_files_are_never_reused_as_live_ones(self):
        self.studio().video("clip", "a snail", seconds=4)
        calls, request = self.fake_api()
        with mock.patch.object(studio.requests, "request", side_effect=request):
            self.live().video("clip", "a snail", seconds=4)
        self.assertEqual(sum(m == "POST" for m, _ in calls), 1)

    def test_key_is_never_written_to_disk(self):
        _, request = self.fake_api()
        with mock.patch.object(studio.requests, "request", side_effect=request):
            self.live().video("clip", "a snail", seconds=4)
        self.assertNotIn("test-key", (Path(self.tmp.name) / "ledger.jsonl").read_text())

    # ---- output
    def test_finished_film_passes_its_own_check(self):
        s = self.studio()
        clips = [s.video(f"c{i}", "x", seconds=4) for i in range(2)]
        joined = s.join(clips, "joined")
        voice = s.tone(3)
        film = s.mix(joined, "film", voices=[(voice, 0.5)], music=s.music(8))
        film = s.captions(film, [(0.5, 3, "A snail carries a letter")], "film-captioned")
        report = s.check(film, seconds=(7.5, 8.5))
        self.assertEqual([r for r in report if not r[1]], [])

    def test_check_catches_wrong_size_and_length(self):
        s = self.studio()
        clip = s.video("c", "x", seconds=4)
        failed = {name for name, ok, _ in s.check(clip, size=(720, 1280), seconds=(10, 20)) if not ok}
        self.assertLessEqual({"size", "length"}, failed)

    def test_join_accepts_silent_and_odd_sized_clips(self):
        s = self.studio()
        frames = (studio.Image.new("RGB", (320, 180), "red") for _ in range(24))
        silent = s.encode(frames, "silent", fps=12)
        out = studio.probe(s.join([silent, s.video("c", "x", seconds=4)], "j"))
        self.assertTrue(out["audio"])
        self.assertAlmostEqual(out["seconds"], 6, delta=0.2)

    def test_vertical_version(self):
        s = self.studio()
        self.assertEqual(studio.probe(s.vertical(s.video("c", "x", seconds=4), "v"))["size"], (720, 1280))


if __name__ == "__main__":
    unittest.main()
