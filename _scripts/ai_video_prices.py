#!/usr/bin/env python3
"""Keep the AI video cost calculator up to date. Standard library only.

  ai_video_prices.py add "Model 3" --provider Acme --price 0.05 --url https://...      pay per second, picture or 1,000 characters
  ai_video_prices.py add "Model 3" --provider "Acme Pro" --plan 30 --credits 3000 --per-unit 10 --url https://...
  ai_video_prices.py add "Model 3" --provider Acme --free --per-day 5 --url https://...
  ai_video_prices.py check             find mistakes, and list prices not checked for 30 days
  ai_video_prices.py list              every tool, cheapest rate first

Options for add: --kind video|image|voice, --max-clip SECONDS, --per-clip FEE, --source official|reseller|third-party, --note TEXT.
Adding a tool that is already listed updates it and sets its check date to today. The calculator page needs no change.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "courses" / "ai-video-certified" / "prices.json"
KINDS = ("video", "image", "voice")
SOURCES = ("official", "reseller", "third-party")
NEEDS = {"metered": ("price",), "plan": ("price", "credits", "perUnit"), "free": ()}
OPTIONAL = {"metered": ("perClip",), "plan": (), "free": ("perDay",)}
STALE_DAYS = 30


def load(path=FILE):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def problems(data):
    """Every mistake in the file, in words."""
    bad, seen = [], set()
    for t in data["tools"]:
        name = t.get("id") or t.get("name") or "an entry with no id"
        bad += [f"{name}: {f} is missing" for f in ("id", "name", "provider") if not t.get(f)]
        if name in seen:
            bad.append(f"{name}: listed twice")
        seen.add(name)
        if t.get("kind") not in KINDS:
            bad.append(f"{name}: kind must be one of {', '.join(KINDS)}")
        if t.get("source") not in SOURCES:
            bad.append(f"{name}: source must be one of {', '.join(SOURCES)}")
        if not str(t.get("url", "")).startswith("https://"):
            bad.append(f"{name}: url must start with https://")
        try:
            datetime.date.fromisoformat(t.get("checked", ""))
        except ValueError:
            bad.append(f"{name}: checked must be a date such as 2026-12-28")
        if "maxClip" in t and not positive(t["maxClip"]):
            bad.append(f"{name}: maxClip must be a number above 0")
        billing = t.get("billing", {})
        if billing.get("type") not in NEEDS:
            bad.append(f"{name}: billing type must be one of {', '.join(NEEDS)}")
            continue
        for f in NEEDS[billing["type"]] + tuple(f for f in OPTIONAL[billing["type"]] if f in billing):
            if not positive(billing.get(f)):
                bad.append(f"{name}: billing {f} must be a number above 0")
    return bad


def save(data, path):
    rows = ",\n".join("    " + json.dumps(t, ensure_ascii=False) for t in data["tools"])       # one line per tool, for easy diffs
    Path(path).write_text('{\n  "tools": [\n' + rows + "\n  ]\n}\n", encoding="utf-8")


def add(a):
    data = load(a.file)
    slug = re.sub(r"[^a-z0-9]+", "-", f"{a.name} {a.provider}".lower()).strip("-")
    old = next((t for t in data["tools"] if t["id"] == slug), {})
    if a.free:
        billing = {"type": "free", **({"perDay": a.per_day} if a.per_day is not None else {})}
    elif a.plan is not None:
        billing = {"type": "plan", "price": a.plan, "credits": a.credits, "perUnit": a.per_unit}
    else:
        billing = {"type": "metered", "price": a.price, **({"perClip": a.per_clip} if a.per_clip is not None else {})}
    new = {**old, "id": slug, "name": a.name, "provider": a.provider, "kind": a.kind or old.get("kind", "video"), "billing": billing,
           "source": a.source or old.get("source", "official"), "url": a.url, "checked": datetime.date.today().isoformat()}
    new |= {k: v for k, v in (("maxClip", a.max_clip), ("note", a.note)) if v is not None}
    found = problems({"tools": [new]})
    if found:
        print("Not saved.", *found, sep="\n")
        return 1
    if old:
        data["tools"][data["tools"].index(old)] = new
    else:
        data["tools"].append(new)
    save(data, a.file)
    print(f"{'Updated' if old else 'Added'} {slug}")
    return 0


def check(a):
    data, today = load(a.file), datetime.date.today()
    found = problems(data)
    print(*found or [f"{len(data['tools'])} tools, no mistakes"], sep="\n")
    if not found:
        for t in sorted(data["tools"], key=lambda t: t["checked"]):
            days = (today - datetime.date.fromisoformat(t["checked"])).days
            if days > STALE_DAYS:
                print(f"Check again ({days} days old): {t['id']}  {t['url']}")
    return bool(found)


def show(a):
    def rate(t):
        b = t["billing"]
        return 0 if b["type"] == "free" else b["price"] if b["type"] == "metered" else b["price"] / b["credits"] * b["perUnit"]
    for t in sorted(load(a.file)["tools"], key=lambda t: (KINDS.index(t["kind"]), rate(t))):
        print(f"{t['kind']:<6}${rate(t):<8.4f}{t['id']:<44}{t['checked']}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    for name, run in (("add", add), ("check", check), ("list", show)):
        s = sub.add_parser(name)
        s.set_defaults(run=run)
        s.add_argument("--file", type=Path, default=FILE, help=argparse.SUPPRESS)
        if name == "add":
            s.add_argument("name")
            s.add_argument("--provider", required=True)
            s.add_argument("--url", required=True, help="the page that shows the price")
            how = s.add_mutually_exclusive_group(required=True)
            how.add_argument("--price", type=float, help="US$ per second, per picture, or per 1,000 characters")
            how.add_argument("--plan", type=float, help="US$ a month for a plan with credits")
            how.add_argument("--free", action="store_true")
            for flag in ("--credits", "--per-unit", "--per-day", "--per-clip", "--max-clip"):
                s.add_argument(flag, type=float)
            s.add_argument("--kind", choices=KINDS)
            s.add_argument("--source", choices=SOURCES)
            s.add_argument("--note")
    a = p.parse_args(argv)
    return int(a.run(a))


if __name__ == "__main__":
    sys.exit(main())
