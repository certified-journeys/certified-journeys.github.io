"""GitHub Sync must never lose progress, and course pages must use the one shared window."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Sync(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_sync_cases(self):
        run = subprocess.run(["node", str(Path(__file__).with_name("sync_cases.js")), str(ROOT / "github-sync.js")],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("0 failed", run.stdout)

    def test_course_pages_use_the_shared_window(self):
        pages = sorted((ROOT / "courses").glob("*/index.html"))
        self.assertTrue(pages)
        for page in pages:
            html = page.read_text(encoding="utf-8")
            with self.subTest(course=page.parent.name):
                self.assertEqual(html.count('id="sync-badge" onclick="openGHModal()"'), 1)
                self.assertEqual(html.count('src="../../github-sync.js"'), 1)
                self.assertIsNone(re.search(r'saveGHCreds|class="gh-|Fine-grained|GHSync\.saveCreds\(', html))
                save = html[html.index("function saveState"):]
                save = save[:save.index("localStorage.setItem")]
                # Every change needs a time, or a newer copy can lose to an older one.
                self.assertRegex(save, r"(^|[;{])\s*state\.lastActivity\s*=")


if __name__ == "__main__":
    unittest.main()
