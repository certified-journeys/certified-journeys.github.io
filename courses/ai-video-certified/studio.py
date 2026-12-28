"""studio.py: the small video studio behind AI Video Creator, shared by all seven days.

Practice mode (the default) is free: stills and clips are labelled stand-ins made on this computer.
Live mode sends requests to Meta's Model API and spends money, inside two hard caps:
the day's cap, and US$100 for the whole course. Every request is written to ledger.jsonl.
"""
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import textwrap
import time
import urllib.request
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

API = "https://api.meta.ai/v1"
IMAGE_MODEL, VIDEO_MODEL = "muse-image-2.0", "muse-video-2.0"
PER_IMAGE, PER_SECOND = 0.01, 0.08      # US$, https://dev.meta.ai/docs/pricing-rate-limits (read 2026-12-28)
COURSE_CAP = 100.0
SIZES = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (720, 720)}
VOICE_FILES = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".wav": "audio/wav", ".mp4": "video/mp4"}


class OverBudget(RuntimeError):
    """Raised before a request is sent, so nothing has been spent."""


# ------------------------------------------------------------------ ffmpeg
def ffmpeg_path():
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def ff(*args):
    """Run ffmpeg and return its log. Errors show ffmpeg's own last lines."""
    r = subprocess.run([ffmpeg_path(), "-hide_banner", "-nostdin", "-y", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ffmpeg failed:\n" + "\n".join(r.stderr.splitlines()[-8:]))
    return r.stderr


def probe(path):
    """Size, frame rate, length in seconds, and whether there is sound."""
    log = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    size = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", log)
    fps = re.search(r"([\d.]+) fps", log)
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    if not length:
        raise RuntimeError(f"{path} is not a readable media file")
    h, m, s = length.groups()
    return {"size": tuple(map(int, size.groups())) if size else None, "fps": float(fps.group(1)) if fps else None,
            "seconds": int(h) * 3600 + int(m) * 60 + float(s), "audio": "Audio:" in log}


def font(size):
    return ImageFont.load_default(size)


def data_url(path):
    path = Path(path)
    return f"data:{MIME[path.suffix.lower()]};base64,{base64.b64encode(path.read_bytes()).decode()}"


class Studio:
    def __init__(self, day, cap, live=False, root="studio_out", key=None):
        self.day, self.cap, self.live = day, float(cap), live
        self.root = Path(root)
        self.out = self.root / f"day-{day:02d}"
        self.out.mkdir(parents=True, exist_ok=True)
        self.ledger = self.root / "ledger.jsonl"
        self.poll_seconds = 15
        self._key = key or os.environ.get("MODEL_API_KEY")
        self._voice = None
        if live and not self._key:
            raise RuntimeError("Live mode needs MODEL_API_KEY. Create a key at https://dev.meta.ai, or use live=False.")
        print(f"Day {day}: {'LIVE, spends real money' if live else 'practice mode, free'}. "
              f"Day cap ${self.cap:.2f}, spent so far on the course ${self.spent():.2f}.")

    # -------------------------------------------------------------- money
    def _rows(self):
        """The latest ledger line for each request."""
        rows = {}
        if self.ledger.exists():
            for line in self.ledger.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                rows[row["id"]] = row
        return rows

    def _log(self, key, name, kind, cost, status, job=None, attempt=0):
        row = dict(id=f"{key}/{attempt}", key=key, attempt=attempt, day=self.day, name=name, kind=kind,
                   cost=round(cost, 4), status=status, job=job, at=time.strftime("%Y-%m-%d %H:%M:%S"))
        with self.ledger.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def spent(self, day=None):
        """Live spending. Failed jobs are counted too, so the real bill can only be lower."""
        return round(sum(r["cost"] for r in self._rows().values() if day in (None, r["day"])), 4)

    @staticmethod
    def price(images=0, seconds=0, motion=None):
        """US$ for a request. A motion reference video is billed like output."""
        return images * PER_IMAGE + (seconds + (probe(motion)["seconds"] if motion else 0)) * PER_SECOND

    def plan(self, shots, takes=2):
        """Print what a list of (name, seconds) costs before you buy it."""
        total = sum(s for _, s in shots) * PER_SECOND * takes
        for name, s in shots:
            print(f"  {name:<28}{s:>3} s x {takes} takes = ${s * takes * PER_SECOND:.2f}")
        print(f"  Total ${total:.2f}. Left today ${self.cap - self.spent(self.day):.2f}.")
        return total

    def _allow(self, cost, name):
        today, total = self.spent(self.day), self.spent()
        if today + cost > self.cap + 1e-9:
            raise OverBudget(f"{name} costs ${cost:.2f}, but only ${self.cap - today:.2f} of today's ${self.cap:.2f} is left.")
        if total + cost > COURSE_CAP + 1e-9:
            raise OverBudget(f"{name} costs ${cost:.2f}, but only ${COURSE_CAP - total:.2f} of the course's ${COURSE_CAP:.0f} is left.")

    def report(self):
        rows = self._rows().values()
        for day in sorted({r["day"] for r in rows}):
            print(f"Day {day}: ${self.spent(day):.2f} in {sum(r['day'] == day for r in rows)} requests")
        print(f"Course total ${self.spent():.2f} of ${COURSE_CAP:.0f}")

    # -------------------------------------------------------------- pictures and clips
    def _call(self, method, path, **kw):
        r = requests.request(method, API + path, headers={"Authorization": f"Bearer {self._key}"}, timeout=300, **kw)
        if not r.ok:
            raise RuntimeError(f"{method} {path} returned {r.status_code}: {r.text[:400]}")
        return r

    @staticmethod
    def _fingerprint(kind, body, files, take):
        h = hashlib.sha256(json.dumps([kind, body, take], sort_keys=True).encode())
        for f in files:
            h.update(Path(f).read_bytes())
        return h.hexdigest()[:10]

    def _target(self, name, key, suffix):
        return self.out / f"{name}-{'live' if self.live else 'practice'}-{key}{suffix}"

    def image(self, name, prompt, refs=(), size="1280x720", take=1):
        """A still. `refs` are images named @Image1, @Image2 ... in the prompt. Same request, same file, paid once."""
        body = {"model": IMAGE_MODEL, "prompt": prompt, "size": size, "output_format": "png"}
        key = self._fingerprint("image", body, refs, take)
        path = self._target(name, key, ".png")
        if path.exists():
            return path
        if not self.live:
            w, h = map(int, size.split("x"))
            self._stand_in(name, prompt, (w, h)).save(path)
            return path
        self._allow(PER_IMAGE, name)
        if refs:
            body["images"] = [{"image_url": data_url(r)} for r in refs]
        r = self._call("POST", "/images/edits" if refs else "/images/generations", json=body)
        path.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
        self._log(key, name, "image", PER_IMAGE, "completed")
        return path

    def video(self, name, prompt, refs=(), seconds=6, ratio="16:9", motion=None, voices=(), take=1):
        """A clip with sound, 4 to 30 seconds. Raise `take` to buy another version of the same shot.

        refs    images, named @Image1, @Image2 ... in the prompt
        motion  a clip to copy camera and movement from, named @Video1 (billed as well)
        voices  short voice samples, named @Audio1, @Audio2 ...
        """
        body = {"model": VIDEO_MODEL, "prompt": prompt, "duration": int(seconds), "ratio": ratio}
        files = [*refs, *([motion] if motion else []), *voices]
        key = self._fingerprint("video", body, files, take)
        path = self._target(name, key, ".mp4")
        if path.exists():
            return path
        if not self.live:
            still = Image.open(refs[0]) if refs else self._stand_in(name, prompt, SIZES[ratio])
            return motion_clip(still, path, seconds, SIZES[ratio], sound=True)
        cost = self.price(seconds=seconds, motion=motion)
        tries = [r for r in self._rows().values() if r["key"] == key]
        waiting = next((r for r in tries if r["status"] == "started" and r["job"]), None)
        if waiting:                                  # the notebook stopped mid-render: collect it, do not buy it again
            job, attempt = {"id": waiting["job"], "status": "queued"}, waiting["attempt"]
        else:
            self._allow(cost, name)
            for field, items, tag in (("reference_images", refs, "image_url"), ("reference_audios", voices, "audio_url"),
                                      ("reference_videos", [motion] if motion else [], "video_url")):
                if items:
                    body[field] = [{tag: data_url(i)} for i in items]
            attempt = len(tries)
            job = self._call("POST", "/videos", json=body).json()
            self._log(key, name, "video", cost, "started", job["id"], attempt)
        print(f"{name}: rendering, usually 1 to 4 minutes")
        while job["status"] in ("queued", "in_progress"):
            time.sleep(self.poll_seconds)
            job = self._call("GET", f"/videos/{job['id']}").json()
        self._log(key, name, "video", cost, job["status"], job["id"], attempt)
        if job["status"] != "completed":
            raise RuntimeError(f"{name} {job['status']}: {(job.get('error') or {}).get('message')}")
        path.write_bytes(self._call("GET", f"/videos/{job['id']}/content").content)
        print(f"{name}: ${cost:.2f}, today ${self.spent(self.day):.2f} of ${self.cap:.2f}")
        return path

    @staticmethod
    def _stand_in(name, prompt, size):
        w, h = size
        hue = int(hashlib.sha256(name.encode()).hexdigest()[:2], 16)
        img = Image.merge("HSV", [Image.new("L", size, hue), Image.new("L", size, 90),
                                  Image.linear_gradient("L").resize(size).point(lambda v: 210 - v // 3)]).convert("RGB")
        d, unit = ImageDraw.Draw(img), min(w, h)
        d.text((w * .05, h * .06), f"PRACTICE STILL: {name}", fill="black", font=font(unit * .05))
        d.multiline_text((w * .05, h * .2), textwrap.fill(prompt[:420], int(w / unit * 38)), fill="black",
                         font=font(unit * .036), spacing=unit * .014)
        return img

    # -------------------------------------------------------------- sound
    def say(self, text, name, voice="af_heart", speed=1.0):
        """Narration as a WAV, spoken on this computer by Kokoro (free, Apache-2.0). First use downloads about 140 MB."""
        path = self.out / f"{name}-{self._fingerprint('voice', [text, voice, speed], (), 1)}.wav"
        if path.exists():
            return path
        try:
            if self._voice is None:
                from kokoro_onnx import Kokoro
                folder = self.root / "voice-model"
                folder.mkdir(exist_ok=True)
                for f in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin"):
                    if not (folder / f).exists():
                        urllib.request.urlretrieve(VOICE_FILES + f, folder / f"{f}.part")
                        (folder / f"{f}.part").rename(folder / f)
                self._voice = Kokoro(str(folder / "kokoro-v1.0.int8.onnx"), str(folder / "voices-v1.0.bin"))
            samples, rate = self._voice.create(text, voice=voice, speed=speed, lang="en-us")
        except (ImportError, OSError) as e:
            print(f"No voice available ({e}). Using a quiet hum of the same length instead.")
            return self.tone(max(1.0, len(text.split()) / 2.5), name + "-hum")
        return write_wav(path, samples, rate)

    def narrate(self, lines, name="line", voice="af_heart", speed=1.0, start=.4, gap=.35):
        """Speak each line and lay them end to end: [{'text', 'wav', 'start', 'end'}]. Pictures are then cut to this."""
        track = []
        for i, text in enumerate(lines, 1):
            wav = self.say(text, f"{name}-{i}", voice, speed)
            end = start + probe(wav)["seconds"]
            track.append({"text": text, "wav": wav, "start": round(start, 2), "end": round(end, 2)})
            start = end + gap
        return track

    def tone(self, seconds, name="tone"):
        t = np.arange(int(seconds * 24000)) / 24000
        return write_wav(self.out / f"{name}.wav", .08 * np.sin(2 * np.pi * 220 * t), 24000)

    def music(self, seconds, name="music", chords=((57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)), beat=2.5):
        """A soft pad made from sine waves. You made it, so nobody can claim it. Chords are MIDI note numbers."""
        rate, out = 44100, np.zeros(int(seconds * 44100))
        for i in range(math.ceil(seconds / beat)):
            a = int(i * beat * rate)
            t = np.arange(min(int(beat * 1.6 * rate), len(out) - a)) / rate
            swell = np.minimum(1, t / .7) * np.exp(-t / 1.8)
            for note in chords[i % len(chords)]:
                f = 440 * 2 ** ((note - 69) / 12)
                out[a:a + len(t)] += swell * (np.sin(2 * np.pi * f * t) + .3 * np.sin(4 * np.pi * f * t))
        out *= np.minimum(1, (seconds - np.arange(len(out)) / rate) / 1.5)
        return write_wav(self.out / f"{name}.wav", .3 * out / (abs(out).max() or 1), rate)

    # -------------------------------------------------------------- editing
    def encode(self, frames, name, fps=24, audio=None):
        """Turn PIL images into a video, one at a time, so long films do not fill the memory."""
        frames = iter(frames)
        first = next(frames)
        path = self.out / f"{name}.mp4"
        sound = ["-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-af", "apad", "-shortest"] if audio else []
        p = subprocess.Popen([ffmpeg_path(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                              "-s", f"{first.width}x{first.height}", "-r", str(fps), "-i", "-", *sound,
                              "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
        p.stdin.write(first.convert("RGB").tobytes())
        for f in frames:
            p.stdin.write(f.convert("RGB").tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("ffmpeg could not write the video; see its message above")
        return path

    def hold(self, image, name, seconds, size=(1280, 720), zoom=1.08):
        """A slow push in on a still: the documentary look, and free."""
        return motion_clip(Image.open(image), self.out / f"{name}.mp4", seconds, size, zoom=zoom)

    def join(self, clips, name, size=(1280, 720), fps=24, trims=None):
        """Cut clips together. `trims` is an optional list of (start, end) seconds, one per clip."""
        args, chain = [], []
        for i, c in enumerate(clips):
            info = probe(c)
            a, b = (trims[i] if trims and trims[i] else (0, info["seconds"]))
            args += ["-i", str(c)]
            chain.append(f"[{i}:v]trim={a}:{b},setpts=PTS-STARTPTS,scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,"
                         f"crop={size[0]}:{size[1]},fps={fps},setsar=1,format=yuv420p[v{i}]")
            chain.append(f"[{i}:a]atrim={a}:{b},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={b - a}[a{i}]"
                         if info["audio"] else f"anullsrc=r=48000:cl=stereo,atrim=0:{b - a}[a{i}]")
        pairs = "".join(f"[v{i}][a{i}]" for i in range(len(clips)))
        path = self.out / f"{name}.mp4"
        ff(*args, "-filter_complex", ";".join(chain) + f";{pairs}concat=n={len(clips)}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k", path)
        return path

    def mix(self, video, name, voices=(), music=None, clip_level=.35, music_level=.22):
        """Lay voice lines [(wav, start second)] and music over a film, then level it to -14 LUFS."""
        info = probe(video)
        args, chain, mixed = ["-i", str(video)], [], []
        if info["audio"]:
            chain.append(f"[0:a]volume={clip_level}[clip]")
            mixed.append("[clip]")
        for i, (wav, start) in enumerate(voices, 1):
            args += ["-i", str(wav)]
            chain.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={int(start * 1000)}:all=1[v{i}]")
            mixed.append(f"[v{i}]")
        if music:
            args += ["-i", str(music)]
            chain.append(f"[{len(voices) + 1}:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_level}[music]")
            mixed.append("[music]")
        chain.append(f"{''.join(mixed)}amix=inputs={len(mixed)}:normalize=0:duration=longest,"
                     f"apad,atrim=0:{info['seconds']},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
        path = self.out / f"{name}.mp4"
        ff(*args, "-filter_complex", ";".join(chain), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", path)
        gap = -14 - loudness(path)                  # a few lines among long silences can still end up too quiet
        if 1 < abs(gap) < 30:
            draft = path.replace(self.out / f"{name}-draft.mp4")
            ff("-i", draft, "-af", f"volume={gap:.1f}dB,alimiter=limit=0.84:level=false", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", path)
            draft.unlink()
        return path

    def captions(self, video, lines, name, y=.84):
        """Burn in captions. `lines` is a list of (start, end, text)."""
        w, h = probe(video)["size"]
        args, chain, last = ["-i", str(video)], [], "[0:v]"
        size = int(min(w, h) * .055)
        for i, (a, b, text) in enumerate(lines, 1):
            img = Image.new("RGBA", (w, h))
            d = ImageDraw.Draw(img)
            wrapped = textwrap.fill(text, int(w * .86 / (size * .52)))
            d.multiline_text((w / 2, h * y), wrapped, font=font(size), anchor="mm", align="center", fill="white",
                             stroke_width=max(2, size // 13), stroke_fill="black")
            png = self.out / f"caption-{name}-{i}.png"
            img.save(png)
            args += ["-i", str(png)]
            chain.append(f"{last}[{i}:v]overlay=enable='between(t,{a},{b})'[o{i}]")
            last = f"[o{i}]"
        path = self.out / f"{name}.mp4"
        ff(*args, "-filter_complex", ";".join(chain), "-map", last, "-map", "0:a?", "-c:v", "libx264", "-crf", "18",
           "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", path)
        for i in range(1, len(lines) + 1):
            (self.out / f"caption-{name}-{i}.png").unlink()
        return path

    def vertical(self, video, name):
        """A 9:16 version: the whole picture in the middle, a blurred copy behind it."""
        path = self.out / f"{name}.mp4"
        ff("-i", video, "-filter_complex", "[0:v]split[a][b];[a]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,"
           "gblur=sigma=24,eq=brightness=-0.12[bg];[b]scale=720:-2[fg];[bg][fg]overlay=0:(H-h)/2,format=yuv420p[v]",
           "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "19", "-c:a", "copy", "-movflags", "+faststart", path)
        return path

    # -------------------------------------------------------------- review
    def contact_sheet(self, video, name="sheet", count=12, columns=4):
        """Frames from across the film in one picture, so faults are easy to see."""
        length = probe(video)["seconds"]
        shots = []
        for i in range(count):
            t, png = length * (i + .5) / count, self.out / "frame.png"
            ff("-ss", f"{t:.2f}", "-i", video, "-frames:v", 1, png)
            img = Image.open(png).convert("RGB")
            img.thumbnail((320, 320))
            ImageDraw.Draw(img).text((6, 4), f"{t:.1f}s", fill="white", font=font(18), stroke_width=2, stroke_fill="black")
            shots.append(img)
        w, h = shots[0].size
        grid = Image.new("RGB", (w * columns, h * math.ceil(count / columns)))
        for i, img in enumerate(shots):
            grid.paste(img, (i % columns * w, i // columns * h))
        grid.save(self.out / f"{name}.png")
        return grid

    def check(self, video, size=(1280, 720), seconds=(5, 180)):
        """The checks a computer can do. Your eyes and ears do the rest."""
        info = probe(video)
        log = ff("-i", video, "-vf", "blackdetect=d=0.7:pix_th=0.05", *(["-af", "ebur128"] if info["audio"] else []), "-f", "null", "-")
        black = re.findall(r"black_start:([\d.]+)", log)
        loud = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
        report = [("size", info["size"] == tuple(size), f"{info['size']}, want {tuple(size)}"),
                  ("length", seconds[0] <= info["seconds"] <= seconds[1], f"{info['seconds']:.1f} s, want {seconds[0]} to {seconds[1]}"),
                  ("sound", info["audio"], "has an audio track" if info["audio"] else "no audio track"),
                  ("loudness", bool(loud) and -17 <= float(loud[-1]) <= -12, f"{loud[-1] if loud else 'none'} LUFS, want about -14"),
                  ("no black gaps", not black, "none" if not black else f"black at {', '.join(black)} s")]
        for label, ok, detail in report:
            print(f"{'PASS' if ok else 'FAIL'}  {label}: {detail}")
        return report


def loudness(path):
    """Average loudness in LUFS, or -70 for silence."""
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", ff("-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"))
    return float(found[-1]) if found else -70.0


def write_wav(path, samples, rate):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return Path(path)


def motion_clip(img, path, seconds, size, zoom=1.08, sound=False, fps=24):
    """Slow zoom into a still. Crops at double size, so the movement stays smooth."""
    w, h = size
    scale = max(w * 2 / img.width, h * 2 / img.height)
    big = img.convert("RGB").resize((math.ceil(img.width * scale), math.ceil(img.height * scale)))
    args = [ffmpeg_path(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    args += ["-f", "lavfi", "-i", "sine=frequency=196:sample_rate=48000", "-af", "volume=0.05", "-c:a", "aac", "-shortest"] if sound else []
    p = subprocess.Popen([*args, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    n = round(seconds * fps)
    for i in range(n):
        z = 1 + (zoom - 1) * i / max(1, n - 1)
        cw, ch, cx, cy = w * 2 / z, h * 2 / z, big.width / 2, big.height / 2
        p.stdin.write(big.resize((w, h), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg could not write the clip; see its message above")
    return Path(path)
