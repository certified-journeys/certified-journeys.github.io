"""Copy the AI video courses' kits into their notebooks: python3 _scripts/embed_studio.py

Each notebook carries its own copy so it runs in Colab without other files. Run this after editing
studio.py (both courses) or free_studio.py (free course).
"""
import json
from pathlib import Path

COURSES = Path(__file__).resolve().parents[1] / "courses"
PAID, FREE = COURSES / "ai-video-certified", COURSES / "ai-video-free-certified"
KITS = {PAID: [PAID / "studio.py"], FREE: [PAID / "studio.py", FREE / "free_studio.py"]}


def main():
    for course, kits in KITS.items():
        for path in sorted((course / "notebooks").glob("*.ipynb")):
            nb = json.loads(path.read_text(encoding="utf-8"))
            changed = False
            for kit in kits:
                mark = f"%%writefile {kit.name}\n"
                source = (mark + kit.read_text(encoding="utf-8").rstrip("\n")).splitlines(True)
                cell = next(c for c in nb["cells"] if "".join(c["source"]).startswith(mark))
                if cell["source"] != source:
                    cell["source"], changed = source, True
            if changed:
                path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"{course.name}/{path.name}: updated")


if __name__ == "__main__":
    main()
