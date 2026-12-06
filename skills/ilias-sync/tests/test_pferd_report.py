"""pferd_report.py: discover titles, same-name warning, known split and snapshot, corrupt report."""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from isync import pferd_report as pr
from isync.config import Course, Source
from tests.test_pferd_cfg import VENV_PY
from tests.fs import POSIX_MODES


def course(key, *titles):
    return Course(key, [key], key, True, "dry-run", [Source(t, f"d{i}") for i, t in enumerate(titles)])


def report(found=(), known=(), warnings=()):
    return {"found": list(found), "known": list(known), "reserved": [], "added": [], "changed": [],
            "deleted": [], "not_deleted": [], "custom": {}, "encountered_warnings": list(warnings),
            "encountered_errors": []}


class Titles(unittest.TestCase):
    def test_drops_root_and_file_entries(self):
        r = report(found=[".", "Algorithmen I", "Algorithmen I/Folien/x.pdf", "Description.html",
                          "Info 1.0", "Leeres Seminar"])
        self.assertEqual(pr.top_titles(r), ["Algorithmen I", "Info 1.0", "Leeres Seminar"])

    def test_dedup_warning(self):
        """PFERD rule: a name without spaces becomes X_1, with spaces X 1; Mathe and Mathe 1 are two different courses."""
        w = pr.dedup_warnings(["Algo", "Algo_1", "Lineare Algebra", "Lineare Algebra 1", "Mathe", "Mathe 1",
                               "Solo 2"])
        self.assertEqual(len(w), 2)
        self.assertIn("「Algo」与「Algo_1」", w[0])

    def test_course_dir_with_extension_like_name_kept(self):
        r = report(found=[".", "Node.js", "Node.js/Folien/x.pdf", "Kurs (B.Sc.)", "Readme.html"])
        self.assertEqual(pr.top_titles(r), ["Kurs (B.Sc.)", "Node.js"])

    def test_dedup_dotted_titles(self):
        w = pr.dedup_warnings(["Info 1.0", "Info 1 1.0", "Kurs (B.Sc.)", "Kurs (B.Sc 1.)", "Ana_1", "Ana"])
        self.assertEqual(len(w), 3)

    @unittest.skipUnless(VENV_PY.exists(), "需要 VENV 里的 PFERD")
    def test_dedup_matches_real_pferd_name_variants(self):
        titles = ["Algo", "Info 1.0", "Kurs (B.Sc.)", "Mathe_I", "A.B.C", "Node.js", "x y.z"]
        code = ("import json,sys\nfrom pathlib import PurePath\nfrom PFERD.deduplicator import name_variants\n"
                "print(json.dumps({t: str(next(name_variants(PurePath(t)))) for t in json.loads(sys.argv[1])}))")
        out = subprocess.run([str(VENV_PY), "-I", "-c", code, json.dumps(titles)],
                             capture_output=True, text=True, check=True).stdout
        for orig, renamed in json.loads(out).items():
            with self.subTest(orig=orig):
                self.assertEqual(pr.dedup_original(renamed), orig)
                self.assertEqual(len(pr.dedup_warnings([orig, renamed])), 1)

    def test_missing_sources_uses_found_not_files(self):
        c = course("algo", "Algorithmen I", "Algo Tut")
        titles = set(pr.top_titles(report(found=[".", "Algorithmen I"])))
        self.assertEqual(pr.missing_sources(c, titles), ["d1"])


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.mirror = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.mirror)

    def test_split_and_subset_only(self):
        a, b = course("algo", "Algorithmen I"), course("bs", "BS")
        old = {"schema": 1, "run_id": "old", "fetched_at": "x", "pferd_warnings": 0, "found_titles": ["BS"],
               "files": ["WS2026/bs/d0/a.pdf"]}
        pr.write_snapshots(self.mirror, "WS2026", [b], report(found=["BS"], known=old["files"]), "old", "x")
        r = report(found=[".", "Algorithmen I", "Algorithmen I/x.pdf"],
                   known=["WS2026/algo/d0/x.pdf", "WS2026/algo/d0/sub/y.pdf", "WS2025/algo/d0/z.pdf",
                          "WS2026/algo", "WS2026/bs/d0/new.pdf"], warnings=["w"])
        pr.write_snapshots(self.mirror, "WS2026", [a], r, "run1", "2026-12-03T18:00:00+01:00")
        snap = pr.load_snapshot(self.mirror, "WS2026", "algo")
        self.assertEqual(snap["files"], ["WS2026/algo/d0/sub/y.pdf", "WS2026/algo/d0/x.pdf"])
        self.assertEqual((snap["found_titles"], snap["pferd_warnings"]), (["Algorithmen I"], 1))
        self.assertEqual(pr.load_snapshot(self.mirror, "WS2026", "bs")["run_id"], "old")
        p = pr.snapshot_path(self.mirror, "WS2026", "algo")
        if POSIX_MODES:
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)

    def test_empty_course_still_found(self):
        c = course("sem", "Leeres Seminar")
        pr.write_snapshots(self.mirror, "WS2026", [c], report(found=[".", "Leeres Seminar"]), "r", "t")
        snap = pr.load_snapshot(self.mirror, "WS2026", "sem")
        self.assertEqual((snap["files"], snap["found_titles"]), ([], ["Leeres Seminar"]))

    def test_missing_and_corrupt_snapshot(self):
        self.assertIsNone(pr.load_snapshot(self.mirror, "WS2026", "x"))
        p = pr.snapshot_path(self.mirror, "WS2026", "x")
        p.parent.mkdir(parents=True)
        good = {"schema": 1, "run_id": "r", "fetched_at": "t", "pferd_warnings": 0, "found_titles": [], "files": []}
        bads = ["{", "[]"] + [json.dumps({**good, k: v}) for k, v in [
            ("files", "a"), ("files", [1]), ("found_titles", [None]), ("schema", True), ("run_id", 1),
            ("fetched_at", None), ("pferd_warnings", -1), ("pferd_warnings", True)]]
        p.write_text(json.dumps(good))
        self.assertEqual(pr.load_snapshot(self.mirror, "WS2026", "x")["run_id"], "r")
        for bad in bads:
            with self.subTest(bad=bad):
                p.write_text(bad)
                with self.assertRaises(pr.ReportError):
                    pr.load_snapshot(self.mirror, "WS2026", "x")


class LoadReport(unittest.TestCase):
    def test_bad_reports(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / ".report"
            with self.assertRaisesRegex(pr.ReportError, "不存在"):
                pr.load_report(p)
            for bad in ["nope", "[]", json.dumps({"found": [1], "known": [], "encountered_warnings": [],
                                                  "encountered_errors": []})]:
                with self.subTest(bad=bad):
                    p.write_text(bad)
                    with self.assertRaises(pr.ReportError):
                        pr.load_report(p)

    @unittest.skipUnless(VENV_PY.exists(), "需要 VENV 里的 PFERD")
    def test_reads_report_stored_by_real_pferd(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / ".report"
            code = ("import sys\nfrom pathlib import PurePath\nfrom PFERD.report import Report\nr=Report()\n"
                    "[r.found(PurePath(x)) for x in ['.', 'Algorithmen I', 'Algorithmen I/F/x.pdf']]\n"
                    "r.mark(PurePath('WS2026/algo/d0/F/x.pdf'))\nr.encountered_warnings.append('w')\n"
                    "r.store(PurePath(sys.argv[1]))")
            subprocess.run([str(VENV_PY), "-I", "-c", code, str(p)], check=True)
            r = pr.load_report(p)
            self.assertEqual(pr.top_titles(r), ["Algorithmen I"])
            self.assertEqual(pr.split_known(r, "WS2026", [course("algo", "Algorithmen I")]),
                             {"algo": ["WS2026/algo/d0/F/x.pdf"]})
            self.assertEqual(r["encountered_warnings"], ["w"])


if __name__ == "__main__":
    unittest.main()
