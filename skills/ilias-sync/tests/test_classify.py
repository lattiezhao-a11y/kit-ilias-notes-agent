"""classify / place: keyword rules, nearest-folder rule, carrier words, exam words, override rules, default category, filename fallback, three ways of handling duplicate names."""
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from isync import layout
from isync.classify import classify, classify_rules, place, source_of
from isync.config import ConfigError, Source
from tests.fixtures import course, make_files
from tests.test_config import CFG_ROOT
from tests.test_match_early import M

SETTINGS = tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))
R = classify_rules(SETTINGS)
SRC = Source("Algorithmen I", "main")


def cat(path, src=SRC, rules=R):
    return classify(M(path, "s"), src, rules)[0]


class Classify(unittest.TestCase):
    def test_prd_table(self):
        cases = {"Übungsblätter/blatt_07.pdf": "Uebung", "Folien/14_strings.pdf": "Vorlesung",
                 "Probeklausur/probe.pdf": "_neu", "Vorlesung/Übungsfolien/u3.pdf": "Uebung",
                 "Folien/Probeklausur.pdf": "_neu", "Tutorium/t.pdf": "Uebung", "Blatt 3/b.pdf": "Uebung",
                 "Uebung/x.pdf": "Uebung", "tutorial-01/s.pdf": "Uebung", "Tutoriumsfolien/a.pdf": "Uebung",
                 "Tutorial Slides/a.pdf": "Uebung", "Uebung 1 Folien/a.pdf": "Uebung",
                 "Vorlesung und Übung/a.pdf": "_neu", "Skript/s.pdf": "Vorlesung", "root.pdf": "Vorlesung",
                 "Übungen/Vorlesung/a.pdf": "Vorlesung", "Exercise Sheets/e.pdf": "Uebung",
                 "Material/Merkblatt.pdf": "Uebung", "Altklausuren/k.pdf": "_neu", "Folien/Exam_2024.pdf": "_neu"}
        for path, want in cases.items():
            with self.subTest(path=path):
                self.assertEqual(cat(path), want)

    def test_reason_given(self):
        self.assertIn("Übungsblätter", classify(M("Übungsblätter/b.pdf", "s"), SRC, R)[1])

    def test_filename_fallback_switch(self):
        self.assertEqual(cat("Material/blatt_07.pdf"), "Uebung")
        off = classify_rules({**SETTINGS, "classify": {**SETTINGS["classify"], "filename_fallback": False}})
        self.assertEqual(cat("Material/blatt_07.pdf", rules=off), "Vorlesung")

    def test_overrides_and_default_category(self):
        s = Source("A", "main", uebung_patterns=[r"^Material/Woche \d+/Aufgaben/"])
        self.assertEqual(cat("Material/Woche 3/Aufgaben/a.pdf", s), "Uebung")
        both = Source("A", "main", uebung_patterns=["a"], vorlesung_patterns=["a"])
        self.assertEqual(cat("a.pdf", both), "_neu")
        self.assertEqual(cat("Folien/x.pdf", Source("A", "tut", default_category="Uebung")), "Uebung")

    def test_rules_validated(self):
        hostile = [float("nan"), float("inf"), float("-inf"), -1, True, "", 0]
        for k in ("uebung_regex", "lecture_regex", "carrier_regex", "review_regex", "filename_fallback"):
            vals = hostile + ["("] if k != "filename_fallback" else [v for v in hostile if v is not True] + ["true"]
            for v in vals:
                with self.subTest(k=k, v=v), self.assertRaises(ConfigError):
                    classify_rules({**SETTINGS, "classify": {**SETTINGS["classify"], k: v}})
            with self.subTest(missing=k), self.assertRaises(ConfigError):
                classify_rules({**SETTINGS, "classify": {x: y for x, y in SETTINGS["classify"].items() if x != k}})
        for bad in ({}, {"classify": "x"}):
            with self.assertRaises(ConfigError):
                classify_rules(bad)

    def test_precedence_nfd_and_source_of(self):
        s = Source("A", "main", default_category="Uebung", vorlesung_patterns=["Klausur"])
        self.assertEqual(cat("Klausur/k.pdf", s), "Vorlesung")
        self.assertEqual(cat("Probeklausur/k.pdf", Source("A", "main", default_category="Uebung")), "Uebung")
        self.assertEqual(cat("U\u0308bungsbla\u0308tter/b.pdf"), "Uebung")
        c = course(sources=(("A", "main"), ("T", "tut")))
        self.assertEqual(source_of(c, M("x.pdf", "s", src="tut")).title, "T")


class Place(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = self.tmp / "Algo"
        make_files(self.root, {"Vorlesung/04.pdf": "old", "_neu/n.pdf": "x"})
        self.lay = layout.resolve(self.root, SETTINGS, course(folder="Algo"))

    def test_existing_same_name_goes_to_neu_with_prefix(self):
        got = place([(M("Kapitel 4/04.pdf", "s"), "Vorlesung")], self.lay)
        self.assertEqual(got["WS2026/algo/main/Kapitel 4/04.pdf"][:2], ("_neu", "_neu/Kapitel 4__04.pdf"))

    def test_plan_collision_prefix_then_suffix(self):
        ms = [(M("A/x.pdf", "1"), "Vorlesung"), (M("B/x.pdf", "2"), "Vorlesung"), (M("C/B/x.pdf", "3"), "Vorlesung")]
        got = {k: v[1] for k, v in place(ms, self.lay).items()}
        self.assertEqual(got, {"WS2026/algo/main/A/x.pdf": "Vorlesung/x.pdf",
                               "WS2026/algo/main/B/x.pdf": "Vorlesung/B__x.pdf",
                               "WS2026/algo/main/C/B/x.pdf": "Vorlesung/B__x-2.pdf"})

    def test_root_level_prefix_uses_source_dir_and_neu_suffix(self):
        got = place([(M("04.pdf", "s"), "Vorlesung"), (M("n.pdf", "t"), "_neu")], self.lay)
        self.assertEqual(got["WS2026/algo/main/04.pdf"][1], "_neu/main__04.pdf")
        self.assertEqual(got["WS2026/algo/main/n.pdf"][1], "_neu/n-2.pdf")

    def test_case_insensitive_and_missing_dirs(self):
        got = place([(M("a/X.PDF", "1"), "Uebung"), (M("b/x.pdf", "2"), "Uebung")], self.lay)
        self.assertEqual(sorted(v[1] for v in got.values()), ["Uebung/Original/X.PDF", "Uebung/Original/b__x.pdf"])
        got = place([(M("a/04.PDF", "1"), "Vorlesung")], self.lay)
        self.assertEqual(got["WS2026/algo/main/a/04.PDF"][0], "_neu")

    def test_prefix_is_cleaned_and_bounded(self):
        ms = [(M("a:b/04.pdf", "1"), "Vorlesung"), (M(("x" * 150) + "/" + ("y" * 120) + ".pdf", "2"), "Vorlesung"),
              (M(("x" * 150) + "/z/" + ("y" * 120) + ".pdf", "3"), "Vorlesung")]
        got = {k: v[1] for k, v in place(ms, self.lay).items()}
        self.assertEqual(got["WS2026/algo/main/a:b/04.pdf"], "_neu/a-b__04.pdf")
        names = [Path(v).name for v in got.values()]
        self.assertTrue(all(len(n.encode()) <= 200 for n in names))
        self.assertEqual(len({n.casefold() for n in names}), 3)

    def test_nonstandard_layout_dirs(self):
        root = self.tmp / "RO"
        make_files(root, {"vorlesung/v.pdf": "v", "_Neu/x.pdf": "x"})
        lay = layout.resolve(root, SETTINGS, course(folder="RO", dirs={"Uebung": "uebung"}))
        got = {k: v[1] for k, v in place([(M("a/new.pdf", "1"), "Vorlesung"), (M("b/x.pdf", "2"), "_neu"),
                                          (M("c/u.pdf", "3"), "Uebung")], lay).items()}
        self.assertEqual(sorted(got.values()), ["_Neu/x-2.pdf", "uebung/u.pdf", "vorlesung/new.pdf"])

    def test_unsafe_names_cleaned(self):
        got = place([(M("d/.hidden.pdf", "1"), "Vorlesung")], self.lay)
        self.assertEqual(got["WS2026/algo/main/d/.hidden.pdf"][1], "Vorlesung/hidden.pdf")


if __name__ == "__main__":
    unittest.main()
