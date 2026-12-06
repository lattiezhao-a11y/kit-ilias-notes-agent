"""weekly_summary.py: list the courses and note/question-bank files changed this week from git commits, and link the change list."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import weekly_summary as ws  # noqa: E402
from tests import fs  # noqa: E402


class Summary(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp())
        self.addCleanup(fs.rmtree, self.v)
        g = ["git", "-C", str(self.v)]
        subprocess.run(g + ["init", "-q"], check=True)
        subprocess.run(g + ["config", "user.email", "t@example.org"], check=True)
        subprocess.run(g + ["config", "user.name", "t"], check=True)
        for rel in ("Courses/Kurs/kurs_complete.md", "Courses/Kurs/Uebung/Aufgabe/01_A.md",
                    "Courses/Kurs/Vorlesung/_md/VL01.md", "notes/changes/2026-12-06_Kurs.md"):
            (self.v / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.v / rel).write_text("x\n", encoding="utf-8")
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-q", "-m", "w"], check=True)
        self.settings = self.v / "settings.toml"
        self.settings.write_text('link_style = "obsidian"\n[paths]\nchanges_dir = "notes/changes"\nreport_dir = "R"\n',
                                 encoding="utf-8")

    def test_lists_changed_courses(self):
        text = ws.build(self.v, "2000-01-01", "2026-12-06", self.settings)
        self.assertIn("## Kurs", text)
        self.assertIn("`Uebung/Aufgabe/01_A.md`", text)
        self.assertIn("`kurs_complete.md`", text)
        self.assertNotIn("VL01.md", text)  # _md is a conversion artifact, not a note change
        self.assertIn("[[notes/changes/2026-12-06_Kurs]]", text)

    def test_markdown_links_are_relative_to_latest_md(self):
        self.settings.write_text('link_style = "markdown"\n[paths]\nchanges_dir = "notes/changes"\nreport_dir = "R"\n',
                                 encoding="utf-8")
        text = ws.build(self.v, "2000-01-01", "2026-12-06", self.settings)
        self.assertIn("[2026-12-06_Kurs](2026-12-06_Kurs.md)", text)
        self.assertNotIn("[[", text)

    def test_nothing_changed(self):
        self.assertIn("本周没有课程笔记或题库变化", ws.build(self.v, "2090-01-01", "2090-01-07", self.settings))


if __name__ == "__main__":
    unittest.main()
