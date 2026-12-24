#!/usr/bin/env python3
"""Mechanical checks behind the /course-update skill. Standard library + node only.

  course_check.py list                 every course, least recently verified first
  course_check.py audit COURSE         facts to verify: exam, links, packages, model IDs (JSON)
  course_check.py validate COURSE...   structure and saved-progress safety; exit 1 on errors
                                       (--all checks every course)
  course_check.py stamp COURSE STATUS  record a finished check in _data/course-status.json
"""
import argparse
import ast
import datetime
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("current", "updated", "retired")
USER_AGENT = "Mozilla/5.0 (compatible; course-link-check/1.0)"
MODEL_RE = re.compile(
    r"\b(?:claude-(?:opus|sonnet|haiku|fable|instant|[0-9])[\w.-]*|gpt-[0-9][\w.-]*"
    r"|gemini-[0-9][\w.-]*|text-embedding-[\w.-]+)"
)
IGNORED_URL_PARTS = ("fonts.googleapis.com", "fonts.gstatic.com", "colab.research.google.com",
                     "localhost", "127.0.0.1", "example.com", "www.w3.org")

# Reads a JSON array of pages, so one node process (slow to start) serves every course.
# Per page: syntax-check inline scripts, then evaluate only the data constants, which
# every course page declares before `let state`.
NODE_READ_PAGES = r"""
const vm=require('vm');let input='';
const NAMES=['COURSE_ID','STORAGE_KEY','TOTAL_DAYS','NOTEBOOKS','days','topics','exam'];
const TAIL=NAMES.map(n=>`${n}:typeof ${n}==='undefined'?null:${n}`).join(',');
function read(h){
  const re=/<script(?![^>]*\bsrc=)([^>]*)>([\s\S]*?)<\/script>/g;let m;
  while((m=re.exec(h))){ if(/type=["'](?!text\/javascript|module)/.test(m[1])) continue; new vm.Script(m[2]); }
  const start=h.indexOf('const COURSE_ID'), end=h.indexOf('let state', start);
  if(start<0||end<0) throw new Error('course data block not found');
  return JSON.parse(vm.runInNewContext(h.slice(start,end)+`\n;JSON.stringify({${TAIL}})`,{},{timeout:2000}));
}
process.stdin.on('data',d=>input+=d).on('end',()=>{
  console.log(JSON.stringify(JSON.parse(input).map(h=>{
    try{return {data:read(h)};}catch(e){return {error:`${e.name}: ${e.message}`};}
  })));
});"""


class CheckError(Exception):
    pass


def course_ids(root=ROOT):
    return sorted(p.parent.name for p in (root / "courses").glob("*/index.html"))


def read_pages(pages):
    """Course data for each HTML page: a list of {"data": ...} or {"error": ...}."""
    r = subprocess.run(["node", "-e", NODE_READ_PAGES], input=json.dumps(pages), capture_output=True, text=True)
    if r.returncode:
        raise CheckError(r.stderr.strip()[:300])
    return json.loads(r.stdout)


def extract(html):
    page = read_pages([html])[0]
    if "error" in page:
        raise CheckError(page["error"])
    return page["data"]


def item_text(item):
    return item if isinstance(item, str) else item.get("text", "")


def load_notebook(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cell_source(cell):
    src = cell.get("source", "")
    return src if isinstance(src, str) else "".join(src)


def code_cells(notebook):
    return [cell_source(c) for c in notebook.get("cells", []) if c.get("cell_type") == "code"]


# ---------------------------------------------------------------- audit

def find_packages(source):
    """Requirements named on pip install lines, e.g. 'pydantic>=2.0'."""
    found = set()
    for line in source.replace("\\\n", " ").splitlines():
        m = re.match(r"\s*[%!]\s*(?:uv\s+)?pip3?\s+install\s+(.*)", line)
        if not m:
            continue
        for token in re.findall(r'"[^"]*"|\'[^\']*\'|\S+', m.group(1)):
            token = token.strip("\"'")
            if token in ("#", "&&", ";", "|", ">"):
                break
            if re.fullmatch(r"[A-Za-z0-9][\w.-]*(\[[\w,.-]+\])?([<>=!~]=?[\w.*,<>=!~]+)?", token):
                found.add(token)
    return found


def pypi_latest(requirement):
    name = re.split(r"[\[<>=!~]", requirement)[0]
    try:
        req = urllib.request.Request(f"https://pypi.org/pypi/{name}/json", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as r:
            info = json.load(r)
        files = info.get("urls") or [{}]
        return {"requirement": requirement, "latest": info["info"]["version"],
                "released": files[0].get("upload_time", "")[:10]}
    except (OSError, ValueError, KeyError) as e:
        return {"requirement": requirement, "error": str(e)}


def check_url(url):
    """ok | dead (404/410) | unclear (blocked, timeout, 5xx: needs a human or agent look)."""
    result = {"url": url}
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as r:
                result["status"] = "ok"
                if r.geturl().split("#")[0].rstrip("/") != url.split("#")[0].rstrip("/"):
                    result["redirects_to"] = r.geturl()
                result.pop("detail", None)
                return result
        except urllib.error.HTTPError as e:
            result.update(status="dead" if e.code in (404, 410) else "unclear", detail=f"HTTP {e.code}")
        except (OSError, ValueError) as e:
            result.update(status="unclear", detail=str(e)[:120])
    return result


def clean_urls(text):
    urls = set()
    for u in re.findall(r"https?://[^\s\"'<>`)\]}\\]+", text):
        u = u.rstrip(".,;:*")
        if not any(part in u for part in IGNORED_URL_PARTS) and "${" not in u and "$" not in u:
            urls.add(u)
    return urls


def audit(course, root=ROOT, network=True):
    base = root / "courses" / course
    html = (base / "index.html").read_text(encoding="utf-8")
    data = extract(html)
    links = {u: {"index.html"} for u in clean_urls(html)}
    packages, models = {}, {}

    def note(table, key, where):
        table.setdefault(key, set()).add(where)

    for m in MODEL_RE.findall(html):
        note(models, m.rstrip(".-"), "index.html")
    for path in sorted((base / "notebooks").glob("*.ipynb")):
        nb = load_notebook(path)
        where = f"notebooks/{path.name}"
        text = "\n".join(cell_source(c) for c in nb.get("cells", []))
        markdown = "\n".join(cell_source(c) for c in nb.get("cells", []) if c.get("cell_type") == "markdown")
        # Only prose links: URLs in code are often placeholders or API endpoints.
        for u in clean_urls(markdown):
            note(links, u, where)
        for m in MODEL_RE.findall(text):
            note(models, m.rstrip(".-"), where)
        for src in code_cells(nb):
            for p in find_packages(src):
                note(packages, p, where)

    with ThreadPoolExecutor(8) as pool:
        link_results = list(pool.map(check_url, sorted(links))) if network else [{"url": u} for u in sorted(links)]
        pkg_results = list(pool.map(pypi_latest, sorted(packages))) if network else [
            {"requirement": p} for p in sorted(packages)]
    for r in link_results:
        r["used_in"] = sorted(links[r["url"]])
    for r in pkg_results:
        r["used_in"] = sorted(packages[r["requirement"]])

    homepage = (root / "index.html").read_text(encoding="utf-8")
    return {
        "course": course,
        "last_check": load_status(root).get(course),
        "exam": data["exam"],
        "homepage_entry": homepage_entry(homepage, course),
        "readme_lines": [l for l in (root / "README.md").read_text(encoding="utf-8").splitlines()
                         if f"courses/{course}/" in l],
        "days": [{"day": i + 1, "title": d["title"], "tasks": [item_text(t) for t in d["tasks"]]}
                 for i, d in enumerate(data["days"])],
        "links_ok": sum(r.get("status") == "ok" for r in link_results),
        "links_to_review": [r for r in link_results if r.get("status") != "ok" or r.get("redirects_to")],
        "packages": pkg_results,
        "model_ids": {k: sorted(v) for k, v in sorted(models.items())},
    }


# ------------------------------------------------------------- validate

def homepage_entry(homepage, course):
    return next((l.strip() for l in homepage.splitlines()
                 if re.search(rf"\bid:\s*['\"]{re.escape(course)}['\"]", l)), None)


def progress_errors(old, new):
    """Browsers save progress by day and task position, so positions must keep their meaning."""
    errors = []
    for key in ("COURSE_ID", "STORAGE_KEY"):
        if old[key] != new[key]:
            errors.append(f"{key} changed: saved progress would be lost")
    if len(old["days"]) != len(new["days"]):
        errors.append(f"day count changed {len(old['days'])} -> {len(new['days'])}")
    for i, (a, b) in enumerate(zip(old["days"], new["days"]), 1):
        before, after = [item_text(t) for t in a["tasks"]], [item_text(t) for t in b["tasks"]]
        if len(after) < len(before):
            errors.append(f"day {i}: tasks removed ({len(before)} -> {len(after)})")
        moved = [t for t in before if t in after and after.index(t) != before.index(t)]
        if moved:
            errors.append(f"day {i}: task moved to a new position: {moved[0]!r}")
    return errors


def notebook_errors(path):
    try:
        nb = load_notebook(path)
    except ValueError as e:
        return [f"{path.name}: invalid JSON ({e})"]
    errors = []
    for n, src in enumerate(code_cells(nb), 1):
        if src.lstrip().startswith("%%"):
            continue  # cell magic: contents may not be Python
        # Shell and magic lines, including their backslash continuations, are not Python.
        src = re.sub(r"^([ \t]*)[%!](?:[^\n]*\\\n)*[^\n]*", r"\1pass", src, flags=re.M)
        try:
            compile(src, path.name, "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT, dont_inherit=True)
        except SyntaxError as e:
            errors.append(f"{path.name}: code cell {n} line {e.lineno}: {e.msg}")
    return errors


def structure_errors(course, data, homepage, root):
    base = root / "courses" / course
    errors, count = [], len(data["days"])
    if data["COURSE_ID"] != course:
        errors.append(f"COURSE_ID is {data['COURSE_ID']!r}")
    if data["TOTAL_DAYS"] != count:
        errors.append(f"TOTAL_DAYS={data['TOTAL_DAYS']} but {count} days defined")
    for t in data["topics"] or []:
        if any(not 0 <= d < count for d in t["days"]):
            errors.append(f"topic {t['name']!r} points to a day that does not exist")
    if data["NOTEBOOKS"]:
        if len(data["NOTEBOOKS"]) != count:
            errors.append(f"{len(data['NOTEBOOKS'])} notebooks listed for {count} days")
        for slug in data["NOTEBOOKS"]:
            path = base / "notebooks" / f"{slug}.ipynb"
            errors += notebook_errors(path) if path.exists() else [f"missing notebooks/{slug}.ipynb"]
    entry = homepage_entry(homepage, course)
    if entry is None:
        errors.append("not listed on the homepage")
    else:
        m = re.search(r"totalDays:\s*(\d+)", entry)
        if m and int(m.group(1)) != count:
            errors.append(f"homepage says {m.group(1)} days, course has {count}")
    return errors


def validate(courses, base_ref, root=ROOT):
    """{course: [errors]}, comparing each course with its published version at base_ref."""
    homepage = (root / "index.html").read_text(encoding="utf-8")
    pages, git_errors = {}, {}
    for c in courses:
        rel = f"courses/{c}/index.html"
        pages[c, "new"] = (root / rel).read_text(encoding="utf-8")
        old = subprocess.run(["git", "show", f"{base_ref}:{rel}"], cwd=root, capture_output=True, text=True)
        if old.returncode:
            git_errors[c] = old.stderr.strip()
        else:
            pages[c, "old"] = old.stdout
    read = dict(zip(pages, read_pages(list(pages.values()))))

    result = {}
    for c in courses:
        new, old = read[c, "new"], read.get((c, "old"))
        if "error" in new:
            result[c] = [f"index.html JavaScript: {new['error']}"]
            continue
        errors = structure_errors(c, new["data"], homepage, root)
        if old is None or "error" in old:
            errors.append(f"cannot compare saved-progress safety: {git_errors.get(c) or old['error']}")
        else:
            errors += [f"saved progress: {e}" for e in progress_errors(old["data"], new["data"])]
        result[c] = errors
    return result


# --------------------------------------------------------------- status

def status_path(root):
    return root / "_data" / "course-status.json"


def load_status(root=ROOT):
    path = status_path(root)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def stamp(course, status, note, root=ROOT, today=None):
    data = load_status(root)
    data[course] = {"last_verified": today or datetime.date.today().isoformat(), "status": status, "note": note}
    path = status_path(root)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("audit")
    a.add_argument("course")
    a.add_argument("--offline", action="store_true", help="skip link and PyPI lookups")
    v = sub.add_parser("validate")
    v.add_argument("courses", nargs="*", metavar="COURSE")
    v.add_argument("--all", action="store_true")
    v.add_argument("--base", default="origin/main", help="git ref holding the published version")
    s = sub.add_parser("stamp")
    s.add_argument("course")
    s.add_argument("status", choices=STATUSES)
    s.add_argument("--note", default="")
    args = p.parse_args(argv)

    if args.cmd == "list":
        status = load_status()
        for c in sorted(course_ids(), key=lambda c: (status.get(c, {}).get("last_verified", ""), c)):
            s = status.get(c, {})
            print(f"{s.get('last_verified', 'never'):<12}{s.get('status', '-'):<10}{c}")
        return 0
    known = course_ids()
    wanted = (known if args.all else args.courses) if args.cmd == "validate" else [args.course]
    if not wanted:
        p.error("name a course or pass --all")
    for c in wanted:
        if c not in known:
            p.error(f"unknown course {c!r}; run 'list'")
    if args.cmd == "audit":
        print(json.dumps(audit(args.course, network=not args.offline), indent=2, ensure_ascii=False))
    elif args.cmd == "stamp":
        stamp(args.course, args.status, args.note)
        print(f"stamped {args.course}: {args.status}")
    else:
        results = validate(wanted, args.base)
        for c, errors in results.items():
            print("\n".join(f"ERROR {c}: {e}" for e in errors) or f"OK {c}")
        return 1 if any(results.values()) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
