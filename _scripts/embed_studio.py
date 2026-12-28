"""Copy courses/ai-video-certified/studio.py into the course's notebooks: python3 _scripts/embed_studio.py

Each notebook carries its own copy so it runs in Colab without other files. Run this after editing studio.py.
"""
import json
from pathlib import Path

COURSE = Path(__file__).resolve().parents[1] / "courses" / "ai-video-certified"
MARK = "%%writefile studio.py\n"


def main():
    kit = (MARK + (COURSE / "studio.py").read_text(encoding="utf-8").rstrip("\n")).splitlines(True)
    for path in sorted((COURSE / "notebooks").glob("*.ipynb")):
        nb = json.loads(path.read_text(encoding="utf-8"))
        cell = next(c for c in nb["cells"] if "".join(c["source"]).startswith(MARK))
        if cell["source"] != kit:
            cell["source"] = kit
            path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"{path.name}: updated")


if __name__ == "__main__":
    main()
