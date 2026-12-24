"""Run the Prompt Engineering notebooks with sample answers and check the numbers their text quotes.

    python3 _scripts/tests/test_prompt_notebooks.py      (Day 5 needs: pip install pydantic)

No API key and no network: PROVIDER stays on "sample". The openai and anthropic packages aren't needed.
"""
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "courses/prompt-engineering-certified/notebooks"

# notebook number -> patterns that must appear in its printed output
EXPECTED = {
    1: [],
    2: [r"20%", r"90%", r"80%"],
    3: [r"33%", r"100%", r"74"],
    4: [r"v1_naive +3/10", r"v2_short +5/10", r"v3_source_only +9/10", r"v4_key_facts +10/10"],
    5: [r"JSON mode +1/5", r"Function calling +5/5", r"Structured Outputs +5/5"],
    6: [r"France GDP'\)\n→ France's GDP", r"approximately 68 million", r"quality: 5/5"],
    7: [r"zero_shot +85\.0% .* 90%", r"few_shot +95\.0% .* 100%", r"cot +95\.0% .* 100%"],
}


def run(path):
    output, scope = io.StringIO(), {"__name__": "__main__"}
    for i, cell in enumerate(json.loads(path.read_text(encoding="utf-8"))["cells"]):
        source = "".join(cell["source"])
        if cell["cell_type"] != "code" or source.startswith("%pip"):
            continue
        with contextlib.redirect_stdout(output):
            exec(compile(source, f"{path.name}[cell {i}]", "exec"), scope)
    return output.getvalue(), scope


class PromptNotebooks(unittest.TestCase):
    def test_sample_mode_matches_the_text(self):
        for number, patterns in EXPECTED.items():
            path = next(FOLDER.glob(f"day-{number:02d}-*.ipynb"))
            with self.subTest(notebook=path.name):
                if number == 5 and importlib.util.find_spec("pydantic") is None:
                    self.skipTest("pydantic is not installed")
                output, scope = run(path)
                self.assertEqual(scope["PROVIDER"], "sample", "save notebooks with sample answers on")
                for pattern in patterns:
                    self.assertRegex(output, pattern)

    def test_no_retired_model_or_rejected_setting(self):
        for path in sorted(FOLDER.glob("*.ipynb")):
            with self.subTest(notebook=path.name):
                for cell in json.loads(path.read_text(encoding="utf-8"))["cells"]:
                    if cell["cell_type"] == "code":
                        source = "".join(cell["source"])
                        self.assertNotIn("gpt-4o-mini", source)
                        self.assertNotRegex(source, r"temperature\s*=")


if __name__ == "__main__":
    unittest.main()
