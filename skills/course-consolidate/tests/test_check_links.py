"""check_links.py: whether new links resolve (file, heading, #page, suffix match)."""
import shutil
import tempfile
import unittest
from pathlib import Path

import check_links as cl


class Check(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.v)
        self.c = self.v / "Courses/Kurs"
        (self.c / "Uebung/Aufgabe").mkdir(parents=True)
        (self.c / "Vorlesung").mkdir()
        (self.c / "kurs_complete.md").write_text("# K\n## 1. Kapitel\n### 1.1 Erstes\n", encoding="utf-8")
        (self.c / "Uebung/Aufgabe/01_A.md").write_text("# A\n### Blatt 1\n", encoding="utf-8")
        (self.c / "Vorlesung/VL01.pdf").write_bytes(b"%PDF")

    def lines(self, *ls):
        return [(self.c / "Uebung/Aufgabe/01_A.md", l) for l in ls]

    def test_good_links(self):
        n, bad = cl.check(self.v, self.c, self.lines(
            "[[kurs_complete#1.1 Erstes]] [[Vorlesung/VL01.pdf#page=3|VL]]",
            "[[Courses/Kurs/Uebung/Aufgabe/01_A#Blatt 1]] ![[VL01.pdf]] [[#Blatt 1]]",
            "| [[kurs_complete#1.1 Erstes\\|Kap. 1]] |"))
        self.assertEqual((n, bad), (6, []))

    def test_bad_links(self):
        n, bad = cl.check(self.v, self.c, self.lines("[[kurs_complete#9.9 Fehlt]] [[Gibt/es/nicht.md]]"))
        self.assertEqual(n, 2)
        self.assertTrue(bad[0].startswith("ANCHOR"))
        self.assertTrue(bad[1].startswith("MISSING"))

    def test_markdown_links(self):
        (self.c / "Vorlesung/VL 02.pdf").write_bytes(b"%PDF")
        n, bad = cl.check(self.v, self.c, self.lines(
            "[Kap](../../kurs_complete.md#11-erstes) ![](../../Vorlesung/VL%2002.pdf) [s](<../../Vorlesung/VL 02.pdf#page=2>)",
            "[self](#blatt-1) [web](https://example.org/x) [\\[1\\]](01_A.md)"))
        self.assertEqual((n, bad), (5, []))

    def test_markdown_bad_links(self):
        n, bad = cl.check(self.v, self.c, self.lines("[x](../../kurs_complete.md#1-falsch) [y](fehlt.md)"))
        self.assertEqual(n, 2)
        self.assertTrue(bad[0].startswith("ANCHOR"))
        self.assertTrue(bad[1].startswith("MISSING"))

    def test_slug_duplicates(self):
        self.assertEqual(cl.slug("1.1 Erstes: Ä-Teil (neu)"), "11-erstes-ä-teil-neu")
        self.assertEqual(cl.slugs(["Lösung", "Lösung"]), {"lösung", "lösung-1"})


if __name__ == "__main__":
    unittest.main()
