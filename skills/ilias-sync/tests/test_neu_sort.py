"""neu_sort.py: automatic sorting of _neu (duplicates -> archive, grade sheets -> non-study material, exams -> Altklausur, the rest stays; files are only moved, never deleted)."""
import datetime
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from isync import neu_sort


class Sort(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.v)
        self.c = self.v / "Courses/Kurs"
        (self.c / "_neu").mkdir(parents=True)
        (self.v / "Courses/Andere/Altklausur/Original").mkdir(parents=True)
        (self.v / "Courses/Andere/Altklausur/Original/k_ss_20.pdf").write_bytes(b"%PDF same")
        self.items = []
        for name, data, path in (("k_ss_20.pdf", b"%PDF same", "Altklausuren/k_ss_20.pdf"),
                                 ("Notenskala_SS26.pdf", b"%PDF n", "Info/Notenskala_SS26.pdf"),
                                 ("loesung_2526.pdf", b"%PDF l", "Altklausuren/loesung_2526.pdf"),
                                 ("Raetsel.pdf", b"%PDF r", "Sonstiges/Raetsel.pdf")):
            (self.c / "_neu" / name).write_bytes(data)
            self.items.append({"status": "new", "category": "_neu", "dest_path": f"Courses/Kurs/_neu/{name}",
                               "ilias_path": path, "sha256": hashlib.sha256(data).hexdigest()})
        self.report = {"courses": [{"local_folder": "Kurs", "effective_mode": "apply", "items": self.items,
                                    "layout": {"Altklausur": "Altklausur/Original"}}]}

    def test_rules(self):
        moves = neu_sort.sort_neu(self.v, self.report, "archive/ilias_旧版", "(klausur|exam)",
                                  datetime.date(2026, 12, 6))
        by = {m["file"]: m["to"] for m in moves}
        self.assertEqual(by["k_ss_20.pdf"], "archive/ilias_重复/Kurs/k_ss_20.pdf")
        self.assertEqual(by["Notenskala_SS26.pdf"], "archive/ilias_非学习资料/Kurs/Notenskala_SS26.pdf")
        self.assertEqual(by["loesung_2526.pdf"], "Courses/Kurs/Altklausur/Original/loesung_2526.pdf")
        self.assertIsNone(by["Raetsel.pdf"])
        self.assertTrue((self.c / "_neu/Raetsel.pdf").exists())
        log = (self.v / "archive/_neu归类记录_2026-12-06.tsv").read_text(encoding="utf-8")
        self.assertEqual(len(log.splitlines()), 3)
        self.assertIn("留在 `_neu`", neu_sort.render(moves))

    def test_never_overwrites(self):
        (self.c / "Altklausur/Original").mkdir(parents=True)
        (self.c / "Altklausur/Original/loesung_2526.pdf").write_bytes(b"%PDF other")
        moves = neu_sort.sort_neu(self.v, self.report, "archive/ilias_旧版", "(klausur|exam)")
        m = next(m for m in moves if m["file"] == "loesung_2526.pdf")
        self.assertIsNone(m["to"])
        self.assertEqual((self.c / "Altklausur/Original/loesung_2526.pdf").read_bytes(), b"%PDF other")
        self.assertTrue((self.c / "_neu/loesung_2526.pdf").exists())

    def test_dry_run_courses_untouched(self):
        self.report["courses"][0]["effective_mode"] = "dry-run"
        self.assertEqual(neu_sort.sort_neu(self.v, self.report, "archive/ilias_旧版", "(klausur)"), [])
        self.assertEqual(len(list((self.c / "_neu").iterdir())), 4)


if __name__ == "__main__":
    unittest.main()
