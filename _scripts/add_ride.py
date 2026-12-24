"""Give course pages the Ride look: python3 _scripts/add_ride.py [course-id ...]   (no id: every course)

Adds the heading font, ride.css, ride.js and the line number to courses/<id>/index.html.
Pages that already have them are left alone, so it is safe to run again.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEAD = ('<link href="https://fonts.googleapis.com/css2?family=Anybody:wdth,wght@75..150,500..900&display=swap" rel="stylesheet">\n'
        '<link rel="stylesheet" href="../../ride.css">\n')
SCRIPT = '<script src="../../ride.js"></script>\n'


def lines():
    """The course ids on each line, read from LINES in ride.js."""
    ids = re.findall(r"ids: '([^']+)'", (ROOT / "ride.js").read_text(encoding="utf-8"))
    return [[f"{i}-certified" for i in group.split()] for group in ids]


def add_ride(html, line):
    if "ride.css" in html:
        return html
    if '<html lang="en">' not in html or "</head>" not in html or "</body>" not in html:
        raise ValueError('needs <html lang="en">, </head> and </body>')
    html = html.replace('<html lang="en">', f'<html lang="en" data-line="{line}">', 1).replace("</head>", HEAD + "</head>", 1)
    end = html.rindex("</body>")
    return html[:end] + SCRIPT + html[end:]


def main(ids):
    groups = lines()
    for cid in ids or sorted(p.parent.name for p in ROOT.glob("courses/*/index.html")):
        page = ROOT / "courses" / cid / "index.html"
        if not page.exists():
            sys.exit(f"{cid}: no such course page")
        line = next((n for n, group in enumerate(groups) if cid in group), None)
        if line is None:
            sys.exit(f"{cid}: add it to one of the LINES in ride.js first")
        before = page.read_text(encoding="utf-8")
        after = add_ride(before, line)
        if after != before:
            page.write_text(after, encoding="utf-8")
            print(f"{cid}: added")


if __name__ == "__main__":
    main(sys.argv[1:])
