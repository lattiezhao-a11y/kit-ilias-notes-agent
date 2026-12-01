"""apply_drafts.py: writing draft blocks into notes/question banks (anchors, order, unique FIX, line endings, backup, dry run writes nothing)."""
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import apply_drafts as ad

NOTE = """# Kurs

## 1. Kapitel

### 1.1 Erstes
Text 1.1

```python
# not a heading
```

### 1.2 Zweites
Text 1.2

---

## 2. Kapitel

### 2.1 Drittes
Text 2.1
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        self.course = self.d / "Kurs"
        (self.course / "Uebung/Aufgabe").mkdir(parents=True)
        (self.course / "kurs_complete.md").write_text(NOTE, encoding="utf-8")
        (self.course / "Uebung/Aufgabe/01_A.md").write_bytes(b"# Bank\r\n\r\n### Blatt 1\r\nAlt\r\n")

    def draft(self, text, name="d.md"):
        p = self.d / name
        p.write_text(text, encoding="utf-8")
        return str(p)

    def run_ad(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ad.main([str(self.course), *args])
        return code, out.getvalue(), err.getvalue()

    def note(self):
        return (self.course / "kurs_complete.md").read_text(encoding="utf-8")


class Apply(Base):
    def test_append_at_section_end_skipping_code_fence(self):
        d = self.draft("<!-- 放在 1.1 -->\n@@ UNDER: ### 1.1 Erstes\nNeu A\n@@@\n")
        code, out, _ = self.run_ad(d, "--write", "--backup-dir", str(self.d / "bk"))
        self.assertEqual(code, 0, out)
        t = self.note()
        self.assertLess(t.index("# not a heading"), t.index("Neu A"))
        self.assertLess(t.index("Neu A"), t.index("### 1.2 Zweites"))
        self.assertEqual((self.d / "bk/kurs_complete.md").read_text(encoding="utf-8"), NOTE)

    def test_level3_section_stops_at_rule_and_order_kept(self):
        d = self.draft("@@ UNDER: ### 1.2 Zweites\n#### Eins\nx\n@@@\n@@ UNDER: ### 1.2 Zweites\n#### Zwei\ny\n@@@\n")
        self.run_ad(d, "--write", "--backup-dir", str(self.d / "bk"))
        t = self.note()
        self.assertLess(t.index("#### Eins"), t.index("#### Zwei"))
        self.assertLess(t.index("#### Zwei"), t.index("---"))

    def test_same_level_entries_keep_order(self):
        d = self.draft("@@ BANK: Courses/Kurs/Uebung/Aufgabe/01_A.md\n@@ UNDER: ### Blatt 1\n### Blatt 2\nB\n@@@\n"
                       "@@ BANK: Uebung/Aufgabe/01_A.md\n@@ UNDER: ### Blatt 1\n### Blatt 3\nC\n@@@\n")
        code, out, err = self.run_ad(d, "--write", "--backup-dir", str(self.d / "bk"))
        self.assertEqual(code, 0, err)
        raw = (self.course / "Uebung/Aufgabe/01_A.md").read_bytes()
        self.assertIn(b"\r\n", raw)
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        t = raw.decode().replace("\r\n", "\n")
        self.assertLess(t.index("### Blatt 1"), t.index("### Blatt 2"))
        self.assertLess(t.index("### Blatt 2"), t.index("### Blatt 3"))

    def test_end_and_fix(self):
        d = self.draft("@@ UNDER: END\nSchluss\n@@@\n@@ FIX\nOLD:\n```\nText 2.1\n```\nNEW:\n```\nText 2.1 korrigiert\n```\n@@@\n")
        self.run_ad(d, "--write", "--backup-dir", str(self.d / "bk"))
        t = self.note()
        self.assertTrue(t.rstrip().endswith("Schluss"))
        self.assertIn("Text 2.1 korrigiert", t)

    def test_fix_variants_unfenced_and_inline_path(self):
        d = self.draft("@@ FIX: Courses/Kurs/Uebung/Aufgabe/01_A.md\nOLD:\nAlt\nNEW:\nNeu\n@@@\n")
        code, _, err = self.run_ad(d, "--write", "--backup-dir", str(self.d / "bk"))
        self.assertEqual(code, 0, err)
        self.assertEqual((self.course / "Uebung/Aufgabe/01_A.md").read_bytes(), b"# Bank\r\n\r\n### Blatt 1\r\nNeu\r\n")

    def test_multiline_preamble_comment(self):
        d = self.draft("<!-- Erklärung über\nmehrere Zeilen -->\n\n@@ UNDER: ### 2.1 Drittes\nNeu P\n@@@\n")
        code, _, err = self.run_ad(d, "--write", "--backup-dir", str(self.d / "bk"))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Neu P", self.note())

    def test_errors_write_nothing(self):
        for bad in ("@@ UNDER: ### 9.9 Gibt es nicht\nx\n@@@\n",
                    "@@ FIX\nOLD:\n```\nText\n```\nNEW:\n```\ny\n```\n@@@\n",  # "Text" kommt mehrfach vor
                    "@@ FIX\nOLD:\n```\nfehlt\n```\nNEW:\n```\ny\n```\n@@@\n"):
            code, _, err = self.run_ad(self.draft(bad), "--write", "--backup-dir", str(self.d / "bk"))
            self.assertEqual(code, 1, bad)
            self.assertIn("ERROR", err)
            self.assertEqual(self.note(), NOTE)
            self.assertFalse((self.d / "bk").exists())

    def test_dry_run_writes_nothing(self):
        d = self.draft("@@ UNDER: ### 2.1 Drittes\nNeu\n@@@\n")
        code, out, _ = self.run_ad(d)
        self.assertEqual(code, 0)
        self.assertIn("预演", out)
        self.assertEqual(self.note(), NOTE)

    def test_after_disambiguates(self):
        (self.course / "kurs_complete.md").write_text(NOTE + "\n### 1.1 Erstes\nzweites Vorkommen\n", encoding="utf-8")
        code, _, err = self.run_ad(self.draft("@@ UNDER: ### 1.1 Erstes\nx\n@@@\n"))
        self.assertEqual(code, 1)
        self.assertIn("2 次", err)
        code, _, err = self.run_ad(self.draft("@@ UNDER: ### 1.1 Erstes\n@@ AFTER: ## 2. Kapitel\nNeu\n@@@\n"),
                                   "--write", "--backup-dir", str(self.d / "bk"))
        self.assertEqual(code, 0, err)
        t = self.note()
        self.assertLess(t.index("zweites Vorkommen"), t.index("Neu"))

    def test_new_file(self):
        src = self.draft("# Neue Bank\n", "new.md")
        code, out, _ = self.run_ad("--new", f"{src}=Uebung/Aufgabe/02_B.md", "--write", "--backup-dir", str(self.d / "bk"))
        self.assertEqual(code, 0, out)
        self.assertTrue((self.course / "Uebung/Aufgabe/02_B.md").exists())
        code, _, err = self.run_ad("--new", f"{src}=Uebung/Aufgabe/02_B.md")
        self.assertEqual(code, 1)
        self.assertIn("已存在", err)


if __name__ == "__main__":
    unittest.main()
