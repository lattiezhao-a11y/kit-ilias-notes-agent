"""layout.py / scan.py: standard and non-standard layouts, twin directories, pending directories, derived directories, longest prefix, mirror snapshot filter."""
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from isync import layout, scan
from isync.config import ConfigError
from tests.fixtures import course, make_files
from tests.fs import CASE_SENSITIVE, NFD_DISTINCT
from tests.test_config import CFG_ROOT

SETTINGS = tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))
DERIVED = layout.derived_re(SETTINGS)
RO_DIRS = {"Vorlesung": "vorlesung", "Uebung": "uebung", "extra": {"tutor": "Uebung"}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = self.tmp / "Courses" / "C"

    def lay(self, dirs=None):
        return layout.resolve(self.root, SETTINGS, course(folder="C", dirs=dirs))


class Resolve(Base):
    def test_standard(self):
        make_files(self.root, {"Vorlesung/a.pdf": "a", "Uebung/Original/b.pdf": "b", "Altklausur/Original/k.pdf": "k"})
        lay = self.lay()
        self.assertEqual(lay.dirs, {"Vorlesung": "Vorlesung", "Uebung": "Uebung/Original",
                                    "Altklausur": "Altklausur/Original"})
        self.assertEqual((lay.to_create, lay.ambiguous), ([], []))
        self.assertEqual(lay.category_of("Uebung/Original/x/b.pdf"), "Uebung")
        self.assertEqual(lay.category_of("Uebung/Aufgabe/01.md"), "其他")
        self.assertEqual(lay.category_of("root.pdf"), "其他")
        self.assertEqual(lay.category_of("_neu/x.pdf"), "_neu")

    def test_rechnerorganisation(self):
        make_files(self.root, {"vorlesung/v.pdf": "v", "uebung/blatt04/u.pdf": "u", "tutor/t.pdf": "t"})
        lay = self.lay(RO_DIRS)
        self.assertEqual((lay.dirs["Vorlesung"], lay.dirs["Uebung"]), ("vorlesung", "uebung"))
        self.assertEqual(lay.extra, {"tutor": "Uebung"})
        self.assertEqual(lay.to_create, ["Altklausur"])
        self.assertEqual(lay.category_of("tutor/t.pdf"), "Uebung")
        self.assertEqual(lay.category_of("uebung/blatt04/u.pdf"), "Uebung")

    def test_lowercase_reused_without_dirs(self):
        make_files(self.root, {"vorlesung/v.pdf": "v", "uebung/u.pdf": "u"})
        lay = self.lay()
        self.assertEqual(lay.dirs["Vorlesung"], "vorlesung")
        self.assertEqual(lay.dirs["Uebung"], "uebung/Original")
        self.assertIn("Uebung", lay.to_create)
        self.assertEqual(lay.category_of("vorlesung/v.pdf"), "Vorlesung")

    @unittest.skipUnless(CASE_SENSITIVE, "file system ignores case")
    def test_twin_dirs_ambiguous(self):
        make_files(self.root, {"Vorlesung/a.pdf": "a", "vorlesung/b.pdf": "b"})
        self.assertTrue(self.lay().ambiguous)

    def test_missing_dirs_to_create_and_root_lecture(self):
        make_files(self.root, {"Vorlesung_SS26.pdf": "x", "Uebung/u.pdf": "u"})
        lay = self.lay()
        self.assertEqual(lay.dirs["Vorlesung"], "Vorlesung")
        self.assertEqual(sorted(lay.to_create), ["Altklausur", "Uebung", "Vorlesung"])
        self.assertEqual(lay.category_of("Vorlesung_SS26.pdf"), "其他")

    def test_missing_extra_and_longest_prefix(self):
        make_files(self.root, {"Uebung/Original/x.pdf": "x", "Uebung/Original/Klausur/k.pdf": "k"})
        lay = self.lay({"extra": {"Uebung/Original/Klausur": "Altklausur", "nope": "Uebung"}})
        self.assertEqual(lay.missing_extra, ["nope"])
        self.assertEqual(lay.category_of("Uebung/Original/Klausur/k.pdf"), "Altklausur")

    @unittest.skipUnless(CASE_SENSITIVE, "file system ignores case")
    def test_twin_in_middle_segment_keeps_tail(self):
        make_files(self.root, {"Uebung/Original/a.pdf": "a", "uebung/b.pdf": "b", "Uebung/Aufgabe/x.pdf": "x"})
        lay = self.lay()
        self.assertEqual(lay.dirs["Uebung"], "Uebung/Original")
        self.assertEqual(len(lay.ambiguous), 1)
        self.assertEqual(lay.category_of("Uebung/Aufgabe/x.pdf"), "其他")

    @unittest.skipUnless(NFD_DISTINCT, "file system normalises Unicode names")
    def test_nfd_twin_is_ambiguous(self):
        (self.root / "Übung").mkdir(parents=True)
        (self.root / "U\u0308bung").mkdir()
        self.assertTrue(self.lay({"Uebung": "Übung"}).ambiguous)

    def test_neu_needs_child_and_prefix_first(self):
        lay = self.lay({"extra": {}})
        self.assertEqual(lay.category_of("_neu"), "其他")
        self.assertEqual(lay.category_of("_NEU/x.pdf"), "_neu")
        make_files(self.root, {"_neu/Uebung/x.pdf": "x"})
        lay = self.lay({"extra": {"_neu/Uebung": "Uebung"}})
        self.assertEqual(lay.category_of("_neu/Uebung/x.pdf"), "Uebung")

    def test_bad_layout_settings(self):
        for bad in ["", "/tmp", "../x", "."]:
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                layout.check_settings({"layout": {**SETTINGS["layout"], "Uebung": bad}})
        with self.assertRaises(ConfigError):
            layout.check_settings({"layout": {k: v for k, v in SETTINGS["layout"].items() if k != "Vorlesung"}})

    def test_bad_derived_regex(self):
        with self.assertRaises(ConfigError):
            layout.derived_re({"layout": {"derived_dir_regex": "("}})


class Scan(Base):
    def test_local_skips_derived_and_symlinks(self):
        make_files(self.root, {"Vorlesung/a.pdf": "a", "Vorlesung/_txt/a.txt": "t", "Aufgabe/_img/i.png": "i",
                               "algo_Vollklausuren_img/x.png": "x", ".obsidian/c": "c", "Vorlesung/.b.pdf.ilias-tmp": "z",
                               "note.md": "n"})
        (self.root / "Vorlesung/link.pdf").symlink_to(self.root / "Vorlesung/a.pdf")
        got = {f.rel_path: f.category for f in scan.scan_local(self.lay(), DERIVED)}
        self.assertEqual(got, {"Vorlesung/a.pdf": "Vorlesung", "note.md": "其他"})

    def test_mirror_known_filter(self):
        pferd = self.tmp / "mirror" / "pferd"
        base = "WS2026/algo/main"
        make_files(pferd, {f"{base}/F/a.pdf": "a", f"{base}/F/old.pdf": "o", f"{base}/F/empty.pdf": "",
                           f"{base}/.hidden.pdf": "h", f"{base}/F/z.pdf.ilias-tmp": "t"})
        c = course()
        files, gone = scan.scan_mirror(pferd, "WS2026", c, {f"{base}/F/a.pdf", f"{base}/F/empty.pdf"})
        self.assertEqual([(f.mirror_path, f.ilias_path, f.source_dir, f.ext) for f in files],
                         [(f"{base}/F/a.pdf", "F/a.pdf", "main", ".pdf")])
        self.assertEqual(gone, [f"{base}/F/old.pdf"])
        self.assertEqual(files[0].sha256, scan.sha256_of(pferd / base / "F/a.pdf"))

    def test_mirror_multi_source_sorted_and_symlink_skipped(self):
        pferd = self.tmp / "mirror" / "pferd"
        make_files(pferd, {"WS2026/algo/tut/a.pdf": "t", "WS2026/algo/main/z.pdf": "m",
                           "WS2026/algo/main/a-b/a.pdf": "1", "WS2026/algo/main/a/z.pdf": "2"})
        (pferd / "WS2026/algo/main/link.pdf").symlink_to(pferd / "WS2026/algo/main/z.pdf")
        c = course(sources=(("T", "tut"), ("M", "main")))
        known = {"WS2026/algo/tut/a.pdf", "WS2026/algo/main/z.pdf", "WS2026/algo/main/a-b/a.pdf",
                 "WS2026/algo/main/a/z.pdf", "WS2026/algo/main/link.pdf"}
        files, gone = scan.scan_mirror(pferd, "WS2026", c, known)
        paths = [f.mirror_path for f in files]
        self.assertEqual(paths, sorted(known - {"WS2026/algo/main/link.pdf"}))
        self.assertEqual(gone, [])

    def test_archive_and_missing_dirs(self):
        make_files(self.tmp / "arch", {"Vorlesung/x__2026-12-03.pdf": "old", "Vorlesung/.y.pdf.ilias-tmp": "tmp"})
        self.assertEqual(scan.scan_archive(self.tmp / "arch"), {scan.sha256_of(self.tmp / "arch/Vorlesung/x__2026-12-03.pdf")})
        self.assertEqual(scan.scan_archive(self.tmp / "none"), set())
        self.assertEqual(scan.scan_local(self.lay(), DERIVED), [])

    def test_derived_regex_matches_settings(self):
        for d in ["_txt", "_img", "_scratch_img", "x_img", ".git"]:
            self.assertTrue(DERIVED.fullmatch(d), d)
        for d in ["Vorlesung", "img", "Original"]:
            self.assertIsNone(DERIVED.fullmatch(d), d)
        self.assertIsInstance(DERIVED, re.Pattern)


if __name__ == "__main__":
    unittest.main()
