"""The free AI video course's kit: never spends, never stops the film, and always says what to do next.

Needs numpy, pillow, requests and imageio-ffmpeg (or ffmpeg on PATH); skipped without them.
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
COURSE = ROOT / "courses" / "ai-video-free-certified"
sys.path[:0] = [str(ROOT / "courses" / "ai-video-certified"), str(COURSE)]
try:
    import free_studio
    import studio
    studio.ffmpeg_path()
    MISSING = None
except (ImportError, RuntimeError) as e:
    MISSING = str(e)


class NotebookCopies(unittest.TestCase):
    def test_every_notebook_carries_both_current_kits(self):
        books = sorted((COURSE / "notebooks").glob("*.ipynb"))
        self.assertEqual(len(books), 7)
        kits = {"studio.py": ROOT / "courses" / "ai-video-certified" / "studio.py", "free_studio.py": COURSE / "free_studio.py"}
        for nb in books:
            cells = ["".join(c["source"]) for c in json.loads(nb.read_text(encoding="utf-8"))["cells"]]
            for name, path in kits.items():
                mark = f"%%writefile {name}\n"
                with self.subTest(notebook=nb.name, kit=name):
                    self.assertEqual([c for c in cells if c.startswith(mark)], [mark + path.read_text(encoding="utf-8").rstrip("\n")])


@unittest.skipIf(MISSING, f"free kit cannot run here: {MISSING}")
class FreeKit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for target in ("requests.request", "requests.post"):
            p = mock.patch(target, side_effect=AssertionError("paid API called"))
            p.start()
            self.addCleanup(p.stop)

    def studio(self, live=True, day=2):
        if live:                                  # stand-in clips are not looked at here, so do not spend time encoding them
            p = mock.patch.object(studio, "motion_clip", side_effect=lambda img, path, *a, **k: path.write_bytes(b"stand-in") and path)
            p.start()
            self.addCleanup(p.stop)
        return free_studio.FreeStudio(day=day, live=live, root=self.root)

    def real_clip(self, seconds=2, size=(854, 480)):
        """A silent clip like the ones open models return."""
        path = self.root / "download.mp4"
        studio.ff("-f", "lavfi", "-i", f"testsrc2=s={size[0]}x{size[1]}:r=16", "-t", seconds, "-pix_fmt", "yuv420p", path)
        return path

    def real_picture(self, size=(1536, 1024)):
        path = self.root / "picture.png"
        studio.Image.new("RGB", size, "teal").save(path)
        return path

    def out(self, fn, *a, **k):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn(*a, **k)
        return buf.getvalue()

    # ---- practice
    def test_practice_mode_asks_for_nothing(self):
        s = self.studio(live=False)
        clip = s.video("clip", "a snail walks", refs=[s.image("still", "a snail")], seconds=4)
        self.assertEqual(studio.probe(clip)["size"], (1280, 720))
        self.assertEqual(s.waiting, {})
        self.assertFalse((self.root / "todo").exists())

    # ---- by hand
    def test_missing_clip_gives_a_stand_in_and_a_job_card(self):
        s = self.studio()
        still = self.real_picture()
        clip = s.video("clip", "Open directly on @Image1. Juno from @Image2 waves.", refs=[still, still], seconds=6, via="flow")
        self.assertIn("-practice-", clip.name)
        (job,) = s.waiting.values()
        card = (job["folder"] / "card.txt").read_text(encoding="utf-8")
        self.assertIn("Juno waves.", card)
        self.assertNotIn("@Image", card)
        self.assertIn(job["save_as"].name, card)
        self.assertTrue((job["folder"] / "start-frame.png").exists())

    def test_downloaded_clip_is_picked_up_and_fitted(self):
        s = self.studio()
        ask = dict(refs=[self.real_picture()], seconds=4, via="flow")
        s.video("clip", "a snail walks", **ask)
        (job,) = s.waiting.values()
        shutil.copy(self.real_clip(seconds=3), job["save_as"])
        clip = s.video("clip", "a snail walks", **ask)
        info = studio.probe(clip)
        self.assertIn("-live-", clip.name)
        self.assertEqual((info["size"], info["fps"], info["audio"]), ((1280, 720), 24.0, True))
        self.assertAlmostEqual(info["seconds"], 4, delta=.15)
        self.assertEqual(s.waiting, {})

    def test_changed_prompt_does_not_reuse_the_old_download(self):
        s = self.studio()
        s.image("still", "a red snail", via="flow")
        (job,) = s.waiting.values()
        shutil.copy(self.real_picture(), job["save_as"])
        self.assertIn("-live-", s.image("still", "a red snail", via="flow").name)
        self.assertIn("-practice-", s.image("still", "a blue snail", via="flow").name)

    def test_picture_is_cropped_to_the_size_asked_for(self):
        s = self.studio()
        s.image("still", "a snail", via="flow")
        (job,) = s.waiting.values()
        shutil.copy(self.real_picture((1536, 1024)), job["save_as"].with_suffix(".jpg"))
        with studio.Image.open(s.image("still", "a snail", via="flow")) as im:
            self.assertEqual(im.size, (1280, 720))

    def test_a_clip_waits_until_its_pictures_are_real(self):
        s = self.studio()
        still = s.image("still", "a snail", via="flow")
        s.video("clip", "a snail walks", refs=[still], seconds=4, via="huggingface")
        self.assertEqual([j["name"] for j in s.waiting.values()], ["still"])
        self.assertEqual([b["name"] for b in s.blocked.values()], ["clip"])

    # ---- by code
    def test_code_provider_result_is_kept_and_not_asked_for_twice(self):
        s = self.studio()
        source, still = self.real_clip(seconds=4), self.real_picture()

        def fake(job, out):
            shutil.copy(source, out)
        with mock.patch.dict(free_studio.CODE, {"huggingface": mock.Mock(side_effect=fake)}):
            a = s.video("clip", "a snail walks", refs=[still], seconds=4, via="huggingface")
            b = s.video("clip", "a snail walks", refs=[still], seconds=4, via="huggingface")
            self.assertEqual(free_studio.CODE["huggingface"].call_count, 1)
        self.assertEqual(a, b)
        self.assertIn("-live-", a.name)

    def test_code_provider_failure_becomes_a_job_card(self):
        s = self.studio()
        with mock.patch.dict(free_studio.CODE, {"huggingface": mock.Mock(side_effect=RuntimeError("quota exceeded"))}):
            clip = s.video("clip", "a snail walks", refs=[self.real_picture()], seconds=4, via="huggingface")
        self.assertIn("-practice-", clip.name)
        (job,) = s.waiting.values()
        self.assertIn("quota exceeded", job["why"])

    def test_a_clip_made_in_flow_instead_is_credited_to_flow(self):
        s = self.studio()
        ask = dict(refs=[self.real_picture()], seconds=4, via="huggingface")
        with mock.patch.dict(free_studio.CODE, {"huggingface": mock.Mock(side_effect=RuntimeError("quota"))}):
            s.video("clip", "x", **ask)
            (job,) = s.waiting.values()
            shutil.copy(self.real_clip(seconds=4), job["save_as"])
            s.video("clip", "x", **ask)
        text = self.out(s.report)
        self.assertIn("Google Flow: 1", text)
        self.assertNotIn("Hugging Face", text)

    def test_daily_allowance_is_respected(self):
        s = self.studio()
        s.daily = {**s.daily, "huggingface": 1}
        call = mock.Mock(side_effect=RuntimeError("no"))
        with mock.patch.dict(free_studio.CODE, {"huggingface": call}):
            for i in range(3):
                s.video(f"clip{i}", "x", refs=[self.real_picture()], seconds=4, via="huggingface")
        self.assertEqual(call.call_count, 1)
        self.assertIn("tomorrow", [j["why"] for j in s.waiting.values()][-1])

    def test_paid_openai_keys_are_not_passed_to_codex(self):
        s = self.studio()
        with mock.patch.dict(free_studio.os.environ, {"OPENAI_API_KEY": "x", "CODEX_API_KEY": "y"}), \
                mock.patch.object(free_studio.shutil, "which", return_value="/usr/bin/codex"), \
                mock.patch.object(free_studio.subprocess, "run") as run:
            s.image("still", "a snail")
        env = run.call_args.kwargs["env"]
        self.assertFalse({"OPENAI_API_KEY", "CODEX_API_KEY"} & set(env))
        self.assertEqual(len(s.waiting), 1)      # codex made no file, so this is not a success

    # ---- planning
    def test_todo_splits_flow_clips_into_days(self):
        s = self.studio()
        for i in range(7):
            s.video(f"clip{i}", "x", refs=[self.real_picture()], seconds=8, via="flow")
        text = self.out(s.todo)
        self.assertIn("7 to make", text)
        self.assertIn("5 today", text)

    def test_unknown_provider_is_refused(self):
        with self.assertRaises(ValueError):
            self.studio().video("clip", "x", via="kaggle")

    def test_rights_list_names_every_provider_used(self):
        s = self.studio()
        s.image("still", "a snail", via="flow")
        (job,) = s.waiting.values()
        shutil.copy(self.real_picture(), job["save_as"])
        s.image("still", "a snail", via="flow")
        self.assertIn("Google Flow", self.out(s.report))


if __name__ == "__main__":
    unittest.main()
