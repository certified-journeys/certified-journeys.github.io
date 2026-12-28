"""free_studio.py: the studio kit with free tiers instead of a paid API.

Each picture or clip names a provider in `via`. Providers that allow it are run from Python. For the others you get a
job card: a folder with the prompt and pictures to use, and the file name to save the result under. Until the real file
arrives, a labelled stand-in keeps the film playable. Allowances were read on 2026-12-28 and change often.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageOps

from studio import SIZES, Studio, ff, probe

PROVIDERS = {   # name: (label, free runs a day or None, what the terms say about using the result)
    "chatgpt": ("ChatGPT Plus, through Codex", 15, "OpenAI's terms assign the output to you. https://openai.com/policies/terms-of-use/"),
    "flow": ("Google Flow", 5, "Google does not claim ownership; no ban on commercial use found, and no explicit yes. "
                               "https://support.google.com/flow/answer/16353333"),
    "huggingface": ("Hugging Face Spaces", 3, "LTX-2.5: yours to publish under $10M revenue, disclose that it is AI. PixRenderer: Apache-2.0. "
                                              "https://ltx.io/model/license"),
    "modal": ("Modal, LTX", None, "LTX: yours to publish under $10M revenue. https://ltx.io/model/license"),
    "colab": ("Google Colab, Wan 2.2", None, "Wan 2.2: Apache-2.0. https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B"),
    "other": ("Another tool", None, "Read that tool's terms before you publish."),
}
STEPS = {
    ("flow", "image"): "At flow.google.com choose Image and 16:9, and add the pictures from this folder. Pictures cost 0 credits.",
    ("flow", "video"): "At flow.google.com choose Video > Frames, and drag in start-frame.png. Pick Veo 3.1 Lite, 16:9, {length} s, ONE output. "
                       "Check that it says 10 credits.",
    ("flow", "motion"): "At flow.google.com choose Video and Omni Flash, 360p, and upload motion.mp4. Check the credits shown before you generate.",
    ("colab", "video"): "In the Wan 2.2 notebook linked in the tracker, choose a T4 GPU, upload start-frame.png, and set width=854, height=480, frames=81.",
    ("chatgpt", "image"): "In ChatGPT, attach the pictures from this folder and paste the prompt.",
}
FLOW_LENGTHS = (4, 6, 8)


def plain(prompt, kind="video"):
    """Turn the @Image1 style of prompt into words that any tool understands."""
    if kind == "image":
        return re.sub(r"@Image(\d+)", r"attached image \1", prompt)
    prompt = re.sub(r"Open directly on @Image1\.\s*|Setting: @Image\d+\.\s*", "", prompt)
    return re.sub(r",? (from|with the voice of|as in|in) @(Image|Audio|Video)\d+", "", prompt)


# ------------------------------------------------------------------ providers that run from Python
def run_codex(job, out):
    """A picture from the ChatGPT Plus plan, through the Codex command line."""
    if not shutil.which("codex"):
        raise RuntimeError("the codex command is not installed on this computer")
    w, h = job["size"]
    task = f"$imagegen {plain(job['prompt'], 'image')} Aspect ratio {w}:{h}. Make exactly one image and copy the final PNG to {out.name} in this folder."
    cmd = ["codex", "exec", task, "-C", str(out.parent.resolve()), "-s", "workspace-write", "--skip-git-repo-check"]
    for r in job["refs"]:
        cmd += ["-i", str(Path(r).resolve())]
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}   # those would be billed
    subprocess.run(cmd, check=True, env=env, stdin=subprocess.DEVNULL, timeout=900)


def run_huggingface(job, out):
    """A clip from a public Space, within the free daily minutes of your account."""
    from gradio_client import Client, handle_file
    token = os.environ.get("HF_TOKEN") or None
    start = handle_file(str(job["refs"][0])) if job["refs"] else None
    if job["motion"]:
        _, video, _ = Client("Enderfga/PixRenderer", token=token, verbose=False).predict(
            structure=handle_file(str(job["motion"])), prompt=plain(job["prompt"]), image=start, role="First frame",
            strength=1, seed=job["take"], fast=False, api_name="/render")
    elif start is None:
        raise RuntimeError("this Space needs an opening picture")
    else:
        video = Client("Upsampler/ltx-2-5", token=token, verbose=False).predict(
            prompt=plain(job["prompt"]), image_path=start, height=576, width=1024, duration_s=float(min(5, job["seconds"])),
            seed=job["take"], randomize_seed=False, decoder="conv", auto_len=False, do_enhance=True, api_name="/generate_video")
    shutil.copy(video["video"] if isinstance(video, dict) else video, out)


def run_modal(job, out):
    """A clip on your own Modal account, through the open-source video toolkit. Set its folder in VIDEO_TOOLKIT."""
    toolkit = os.environ.get("VIDEO_TOOLKIT")
    if not toolkit:
        raise RuntimeError("VIDEO_TOOLKIT is not set; see the Modal setup in the tracker")
    if job["motion"] or not job["refs"]:
        raise RuntimeError("this route needs an opening picture and cannot copy motion")
    frames = 8 * round(job["seconds"] * 3) + 1                       # LTX wants 8n + 1 frames
    subprocess.run(["uv", "run", "tools/ltx2.py", "--prompt", plain(job["prompt"]), "--input", str(Path(job["refs"][0]).resolve()),
                    "--width", "1024", "--height", "576", "--num-frames", str(frames), "--output", str(out.resolve())],
                   cwd=toolkit, check=True, stdin=subprocess.DEVNULL, timeout=1800)


CODE = {"chatgpt": run_codex, "huggingface": run_huggingface, "modal": run_modal}


def fit(src, out, seconds, size):
    """Same size, frame rate and length for every clip, always with sound. Short clips are slowed a little, then held."""
    info, (w, h) = probe(src), size
    slow = min(1.3, max(1, seconds / info["seconds"]))
    sound = f"[0:a]atempo={1 / slow:.4f},aresample=48000,apad[a]" if info["audio"] else "anullsrc=r=48000:cl=stereo[a]"
    ff("-i", src, "-filter_complex", f"[0:v]setpts={slow:.4f}*(PTS-STARTPTS),scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
       f"fps=24,tpad=stop_mode=clone:stop_duration={seconds},setsar=1,format=yuv420p[v];{sound}", "-map", "[v]", "-map", "[a]",
       "-t", seconds, "-c:v", "libx264", "-crf", "18", "-c:a", "aac", out)
    return out


class FreeStudio(Studio):
    def __init__(self, day, live=False, root="studio_out"):
        self.day, self.live, self.cap, self.root = day, live, 0.0, Path(root)
        self.out = self.root / f"day-{day:02d}"
        self.out.mkdir(parents=True, exist_ok=True)
        self.ledger = self.root / "free-ledger.jsonl"
        self.daily = {name: limit for name, (_, limit, _) in PROVIDERS.items()}
        self.waiting, self.blocked, self._voice = {}, {}, None
        print(f"Day {day}: {'LIVE, using free allowances' if live else 'practice mode, nothing is sent anywhere'}. Cost: $0.")

    # -------------------------------------------------------------- pictures and clips
    def image(self, name, prompt, refs=(), size="1280x720", take=1, via="chatgpt"):
        """A still. `refs` are pictures, named @Image1, @Image2 ... in the prompt."""
        return self._make("image", name, prompt, refs, tuple(map(int, size.split("x"))), 0, None, take, via)

    def video(self, name, prompt, refs=(), seconds=6, ratio="16:9", motion=None, take=1, via="huggingface"):
        """A clip. The first picture in `refs` is the opening frame; `motion` is a clip whose camera and timing are copied."""
        return self._make("video", name, prompt, refs, SIZES[ratio], seconds, motion, take, via)

    def _make(self, kind, name, prompt, refs, size, seconds, motion, take, via):
        if via not in PROVIDERS:
            raise ValueError(f"Unknown provider {via!r}. Use one of: {', '.join(PROVIDERS)}")
        files = [*refs, *([motion] if motion else [])]
        key = self._fingerprint(kind, [prompt, size, seconds], files, take)
        suffix = ".png" if kind == "image" else ".mp4"
        path = self._target(name, key, suffix)
        self.waiting.pop(f"{name}-{key}", None)
        self.blocked = {k: b for k, b in self.blocked.items() if b["name"] != name}
        if path.exists():
            return path
        job = dict(name=name, kind=kind, prompt=prompt, refs=list(refs), size=size, seconds=seconds, motion=motion, take=take, via=via)
        if self.live:
            if any("-practice-" in Path(f).name for f in files):
                self.blocked[path.stem] = job
            elif self._collect(job, key, path) or self._run(job, key, path):
                return path
        return self._practice(job, key, suffix)

    def _practice(self, job, key, suffix):
        path = self.out / f"{job['name']}-practice-{key}{suffix}"
        if not path.exists():
            from studio import motion_clip
            still = self._stand_in(job["name"], job["prompt"], job["size"])
            if job["kind"] == "image":
                still.save(path)
            else:
                motion_clip(Image.open(job["refs"][0]) if job["refs"] else still, path, job["seconds"], job["size"], sound=True)
        return path

    def _keep(self, job, source, path):
        """Check a file that arrived, bring it to the right size and length, and store it."""
        if job["kind"] == "image":
            with Image.open(source) as im:
                ImageOps.fit(im.convert("RGB"), job["size"]).save(path)
        else:
            fit(source, path, job["seconds"], job["size"])

    @staticmethod
    def _route(job):
        """Where a job is made by hand. A code provider that failed is replaced by Flow."""
        kind = "motion" if job["motion"] else job["kind"]
        return (job["via"] if (job["via"], kind) in STEPS else "flow"), kind

    def _collect(self, job, key, path):
        """Pick up a file you saved in the inbox."""
        inbox = self.root / "inbox"
        found = [f for f in sorted(inbox.glob(f"{job['name']}-{key}.*")) if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm")]
        if not found:
            return False
        self._keep(job, found[0], path)
        self._note({**job, "via": self._route(job)[0]}, "saved")
        print(f"{job['name']}: picked up from the inbox")
        return True

    def _run(self, job, key, path):
        call, why = CODE.get(job["via"]), "made by hand"
        limit = self.daily[job["via"]]
        if call and limit is not None and self.used(job["via"]) >= limit:
            why = f"today's {limit} free runs are used; run this cell again tomorrow"
        elif call:
            part = self.out / f"part-{key}{path.suffix}"
            self._note(job, "started")
            print(f"{job['name']}: asking {PROVIDERS[job['via']][0]}")
            try:
                call(job, part)
                if not part.exists():
                    raise RuntimeError("it finished without making a file; check your usage and try later")
                self._keep(job, part, path)
                self._note(job, "saved")
                return True
            except Exception as e:           # a free service can fail in many ways, and none of them should stop the film
                why = f"{type(e).__name__}: {str(e)[:200]}"
            finally:
                part.unlink(missing_ok=True)
        self._card(job, key, path.suffix, why)
        print(f"{job['name']}: waiting ({why})")
        return False

    def _card(self, job, key, suffix, why):
        folder, inbox = self.root / "todo" / f"{job['name']}-{key}", self.root / "inbox"
        folder.mkdir(parents=True, exist_ok=True)
        inbox.mkdir(exist_ok=True)
        save_as = inbox / f"{job['name']}-{key}{suffix}"
        pictures = job["refs"] if job["kind"] == "image" else job["refs"][:1]
        for i, r in enumerate(pictures, 1):
            label = f"image-{i}" if job["kind"] == "image" else "start-frame"
            shutil.copy(r, folder / (label + Path(r).suffix))
        if job["motion"]:
            shutil.copy(job["motion"], folder / "motion.mp4")
        length = next((n for n in FLOW_LENGTHS if n >= job["seconds"]), FLOW_LENGTHS[-1])
        route, kind = self._route(job)
        (folder / "card.txt").write_text(
            f"{job['name']} (take {job['take']})\n\nTOOL\n{PROVIDERS[route][0]}\n{STEPS[route, kind].format(length=length)}\n\n"
            f"PROMPT\n{plain(job['prompt'], job['kind'])}\n\nSAVE THE DOWNLOAD AS\n{save_as}\n", encoding="utf-8")
        self.waiting[save_as.stem] = {**job, "folder": folder, "save_as": save_as, "why": why, "route": route}

    # -------------------------------------------------------------- planning and records
    def _note(self, job, status):
        row = dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), day=self.day, name=job["name"], kind=job["kind"], via=job["via"], status=status)
        with self.ledger.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def _notes(self):
        return [json.loads(line) for line in self.ledger.read_text(encoding="utf-8").splitlines()] if self.ledger.exists() else []

    def used(self, via):
        """Runs started today with a provider, whether or not they worked."""
        today = time.strftime("%Y-%m-%d")
        return sum(r["via"] == via and r["status"] == "started" and r["at"].startswith(today) for r in self._notes())

    def spent(self, day=None):
        return 0.0

    def plan(self, shots, takes=2, via="flow"):
        """How many days of free allowance a list of (name, seconds) needs."""
        runs, limit = len(shots) * takes, self.daily[via]
        days = f"{-(-runs // limit)} day(s) at {limit} a day" if limit else "no daily limit published"
        print(f"  {len(shots)} shots x {takes} takes = {runs} clips with {PROVIDERS[via][0]}: {days}. Cost: $0.")
        return runs

    def todo(self):
        """What is left to make by hand, and where to save it. Then run the notebook cell again."""
        if not self.waiting and not self.blocked:
            print("Nothing is waiting." if self.live else "Practice mode: nothing to do by hand.")
            return
        print(f"{len(self.waiting)} to make:")
        clips = 0
        for j in self.waiting.values():
            when = ""
            if j["route"] == "flow" and j["kind"] == "video":
                clips += 1
                when = " [another day]" if clips > self.daily["flow"] else ""
            print(f"  {j['name']:<16}{PROVIDERS[j['route']][0]}{when}\n{'':18}{j['folder'] / 'card.txt'}")
        if clips:
            print(f"Google Flow clips: {min(clips, self.daily['flow'])} today, {max(0, clips - self.daily['flow'])} on another day.")
        if self.blocked:
            print("Blocked until their pictures are real:", ", ".join(b["name"] for b in self.blocked.values()))

    def tools(self):
        """Names of the tools that made real files so far, for your upload notes."""
        return sorted({PROVIDERS[r["via"]][0] for r in self._notes() if r["status"] == "saved"})

    def report(self):
        """Which tools made the film, and what their terms say. Keep this with your upload."""
        saved = [r for r in self._notes() if r["status"] == "saved"]
        for via in dict.fromkeys(r["via"] for r in saved):
            print(f"{PROVIDERS[via][0]}: {sum(r['via'] == via for r in saved)} files. {PROVIDERS[via][2]}")
        print("Cost: $0" + ("" if saved else ". No real pictures or clips yet, only stand-ins."))
