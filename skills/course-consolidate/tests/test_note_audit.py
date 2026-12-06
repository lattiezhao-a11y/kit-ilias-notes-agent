"""note_audit.py: formula intro/run, practice links, source markers, links and headings."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import note_audit as na


def rmtree(path) -> None:
    """shutil.rmtree that also removes read-only files (git objects on Windows)."""
    def retry(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)

GOOD = """# K
## 1. Integration
### 1.1 Trapezregel
The trapezoid rule replaces f by the straight line through both end points:

$$T=(b-a)\\frac{f(a)+f(b)}2$$

> [!note]- Example
> Integrate $x^2$ on $[0,1]$:
> $$T=\\frac{0+1}2$$
> $$=0.5$$

> 🧪 Practice → [[Uebung/Aufgabe/05_Int#Blatt 03 · Aufgabe 2|A2]]
> 📚 [[Uebung/Aufgabe/05_Int|bank]]
"""


def codes(findings):
    return [c for _, c, _ in findings]


class Formula(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(rmtree, self.d)

    def audit(self, text, added=None, name="kurs_complete.md"):
        p = self.d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return na.audit_file(p, added)

    def test_good_note_passes(self):
        self.assertEqual(self.audit(GOOD), [])

    def test_formula_after_heading_or_fold(self):
        self.assertEqual(codes(self.audit("### A\n$$x=1$$\n")), ["C1 FORMULA-INTRO"])
        self.assertEqual(codes(self.audit("### A\n> [!note]- Proof\n> $$\n> x=1\n> $$\n")), ["C1 FORMULA-INTRO"])
        self.assertEqual(codes(self.audit("### A\n<details><summary>Proof</summary>\n\n$$x=1$$\n")), ["C1 FORMULA-INTRO"])

    def test_formula_run(self):
        text = "### A\nThe steps:\n\n" + "$$a$$\n\n" * 4
        self.assertEqual(codes(self.audit(text)), ["C4 FORMULA-RUN"])
        self.assertEqual(self.audit("### A\nThe steps:\n\n" + "$$a$$\n" * 3), [])

    def test_multiline_formula_is_one_block(self):
        self.assertEqual(self.audit("### A\nWe get\n$$\na\\\\\nb\\\\\nc\\\\\nd\n$$\n"), [])

    def test_code_is_ignored(self):
        self.assertEqual(self.audit("### A\n```\n$$x$$\n# not a heading\n```\n"), [])

    def test_practice_links(self):
        links = "".join(f"> 🧪 [[Uebung/Aufgabe/05_Int#A{i}|A{i}]]\n" for i in range(3))
        self.assertEqual(codes(self.audit("### A\nText\n" + links)), ["C5 PRACTICE-LINKS"])
        md = "".join(f"[A{i}](Uebung/Aufgabe/05_Int.md#a{i}) " for i in range(3))
        self.assertEqual(codes(self.audit("### A\n" + md + "\n")), ["C5 PRACTICE-LINKS"])
        # banks themselves link freely
        self.assertEqual(self.audit("### A\nText\n" + links, name="Uebung/Aufgabe/05_Int.md"), [])

    def test_scope_and_sources(self):
        text = "## A\n$$x$$\n## B\nNew text\nmore\n## C\nNew <!-- src: VL01.pdf p.3 -->\n"
        f = self.audit(text, added={3, 4, 5, 6, 7})
        self.assertEqual(codes(f), ["C6 NO-SOURCE"])  # section A untouched, C has a marker
        self.assertEqual(f[0][0], 3)


class Cli(unittest.TestCase):
    def test_git_mode_links_and_headings(self):
        v = Path(tempfile.mkdtemp())
        self.addCleanup(rmtree, v)
        c = v / "Courses/Kurs"
        c.mkdir(parents=True)
        note = c / "kurs_complete.md"
        note.write_text("# K\n## 1. A\nold\n", encoding="utf-8")
        g = ["git", "-C", str(v)]
        subprocess.run(g + ["init", "-q"], check=True)
        subprocess.run(g + ["-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], check=True)
        subprocess.run(g + ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"], check=True)
        backup = v / "backup"
        backup.mkdir()
        shutil.copy(note, backup / "kurs_complete.md")
        note.write_text("# K\n## 1. B\nold\nNew [[kurs_complete#9 Fehlt]] <!-- src: a.pdf p.1 -->\n", encoding="utf-8")
        out = subprocess.run([sys.executable, str(Path(na.__file__)), str(v), str(c), "--backup-dir", str(backup)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("C7 HEADING", out.stdout)
        self.assertIn("C7 LINK", out.stdout)
        self.assertNotIn("C6", out.stdout)


if __name__ == "__main__":
    unittest.main()
