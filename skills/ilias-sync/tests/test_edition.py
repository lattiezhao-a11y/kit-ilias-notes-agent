"""edition.py: semester-marker normalisation, dominant value (ties go to the newer), edition-change detection, missing pdftotext, cache."""
import json
import os
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from isync import edition as ed
from isync.config import ConfigError

REAL = Path(os.environ.get("ISYNC_REAL_COURSES", "/nonexistent"))  # optional: a real Courses/ folder with Algo lecture PDFs


class Tokens(unittest.TestCase):
    def test_normalization(self):
        cases = {"Sommersemester 2025": "SS2025", "WT 2025/2026": "WS2025", "WiSe 26/27": "WS2026",
                 "SoSe 25": "SS2025", "Winter Term 2026/27": "WS2026", "ST 2024": "SS2024", "SS'25": "SS2025",
                 "Wintersemester 2025/26": "WS2025", "WS2526": "WS2025", "WS 25/26": "WS2025", "SS26": "SS2026"}
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(ed.tokens(f"Algo – {text} – Sanders"), [want])

    def test_no_false_hits(self):
        self.assertEqual(ed.tokens("CLASS 2025, Kosten 2025, Blatt 25, SS2624"), [])

    def test_dom_and_title(self):
        self.assertEqual(ed.dom(Counter({"SS2025": 2, "WS2025": 2, "unknown": 9})), "WS2025")
        self.assertIsNone(ed.dom(Counter({"unknown": 3})))
        self.assertEqual(ed.edition_of_title("Algorithmen I (SS 2026)"), "SS2026")
        self.assertIsNone(ed.edition_of_title("Algorithmen I"))


class CourseEdition(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def cache(self, mapping):
        c = ed.Cache(self.tmp)
        patcher = mock.patch.object(ed, "edition_of_pdf", side_effect=lambda p: mapping[p.name])
        patcher.start()
        self.addCleanup(patcher.stop)
        return c

    def test_switched(self):
        c = self.cache({**{f"l{i}": "SS2025" for i in range(6)}, **{f"r{i}": "WS2026" for i in range(6)}})
        e = ed.course_edition([(f"a{i}", Path(f"l{i}")) for i in range(6)],
                              [(f"b{i}", Path(f"r{i}")) for i in range(6)], ["Algorithmen I"], c)
        self.assertEqual((e["switched"], e["local"], e["remote"]), (True, {"SS2025": 6}, {"WS2026": 6}))

    def test_title_used_when_remote_unknown_and_not_older(self):
        c = self.cache({"l": "SS2025", "r": "unknown"})
        e = ed.course_edition([("a", Path("l"))], [("b", Path("r"))], ["Algo (WS 2026/27)"], c)
        self.assertTrue(e["switched"])
        e = ed.course_edition([("a", Path("l"))], [("b", Path("r"))], ["Algo SS 2025"], c)
        self.assertFalse(e["switched"])

    def test_all_unknown_no_switch_and_disabled(self):
        c = self.cache({"l": "unknown", "r": "unknown"})
        self.assertFalse(ed.course_edition([("a", Path("l"))], [("b", Path("r"))], [], c)["switched"])
        e = ed.course_edition([("a", Path("l"))], [("b", Path("r"))], ["Algo WS 2026"], None)
        self.assertEqual((e["local"], e["switched"]), ({}, False))

    def test_cache_persisted_and_reused(self):
        c = self.cache({"l": "SS2025"})
        c.get("sha1", Path("l"))
        c.save()
        data = json.loads((self.tmp / "state" / "edition_cache.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"sha1": "SS2025"})
        with mock.patch.object(ed, "edition_of_pdf", side_effect=AssertionError("不应重算")):
            self.assertEqual(ed.Cache(self.tmp).get("sha1", Path("l")), "SS2025")

    def test_corrupt_cache_ignored(self):
        (self.tmp / "state").mkdir()
        (self.tmp / "state" / "edition_cache.json").write_text("[1]")
        self.assertEqual(ed.Cache(self.tmp).data, {})

    def test_pdftotext_missing(self):
        with mock.patch.object(ed.portable, "pdf_pages", return_value=None):
            self.assertEqual(ed.edition_of_pdf(self.tmp / "x.pdf"), "unknown")

    def test_enabled_validated(self):
        self.assertTrue(ed.enabled({"edition": {"enabled": True}}))
        for bad in [{}, {"edition": {"enabled": 1}}, {"edition": "x"}]:
            with self.assertRaises(ConfigError):
                ed.enabled(bad)


@unittest.skipUnless(shutil.which("pdftotext") and (REAL / "Algo/Vorlesung/04_hashing.pdf").exists(), "需要本机讲义")
class RealPdf(unittest.TestCase):
    def test_kit_lectures(self):
        self.assertRegex(ed.edition_of_pdf(REAL / "Algo/Vorlesung/04_hashing.pdf"), r"^SS20\d\d$")
        self.assertEqual(ed.edition_of_pdf(REAL / "Betriebsystem/Vorlesung/_10-CPU-Caches.pdf"), "WS2025")


if __name__ == "__main__":
    unittest.main()
