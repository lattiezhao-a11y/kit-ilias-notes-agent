"""heading_diff.py: removed/renamed/added headings, # inside code blocks is ignored, duplicate headings counted by occurrence, exit code."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import heading_diff as hd

OLD = """# Algo
## 1 Sorting
### Quicksort
### Mergesort
```python
# not a heading
```
## 2 Hashing
### Beispiel
## 3 Graphs
### Beispiel
"""


class Diff(unittest.TestCase):
    def test_unchanged_and_only_added(self):
        self.assertEqual(hd.diff(OLD, OLD), {"removed": [], "renamed": [], "added": []})
        d = hd.diff(OLD, OLD + "### Dijkstra\n")
        self.assertEqual((d["removed"], d["renamed"]), ([], []))
        self.assertEqual(d["added"], [{"level": 3, "title": "Dijkstra", "parent": "3 Graphs"}])

    def test_code_fence_not_heading(self):
        self.assertNotIn("not a heading", [t for _, t, _ in hd.headings(OLD)])

    def test_rename_detected(self):
        d = hd.diff(OLD, OLD.replace("### Mergesort", "### Merge Sort"))
        self.assertEqual(d["renamed"], [{"level": 3, "old": "Mergesort", "new": "Merge Sort", "parent": "1 Sorting"}])
        self.assertEqual((d["removed"], d["added"]), ([], []))

    def test_removed_and_duplicate_titles(self):
        d = hd.diff(OLD, OLD.replace("## 3 Graphs\n### Beispiel\n", ""))
        self.assertEqual(sorted(r["title"] for r in d["removed"]), ["3 Graphs", "Beispiel"])

    def test_level_change_counts_as_change(self):
        d = hd.diff(OLD, OLD.replace("### Quicksort", "#### Quicksort"))
        self.assertTrue(d["removed"] or d["renamed"])

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t) / "a.md", Path(t) / "b.md"
            a.write_text(OLD, encoding="utf-8")
            b.write_text(OLD + "## 4 New\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(hd.main([str(a), str(b)]), 0)
            self.assertIn("🟢 新增：## 4 New", out.getvalue())
            b.write_text(OLD.replace("## 2 Hashing", "## 2 Hash Tables"), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(hd.main([str(a), str(b)]), 1)
            self.assertIn("🔴 可能改名", out.getvalue())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(hd.main([str(a), str(Path(t) / "none.md")]), 2)


if __name__ == "__main__":
    unittest.main()
