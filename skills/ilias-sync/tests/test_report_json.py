"""report_json / manifest_bridge: mutually exclusive counts and totals, projected values, entry fields, verbose, note status and baseline."""
import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isync import manifest_bridge as mb
from isync import report_json as rj
from isync.match import Item
from isync.plan import CoursePlan, Entry
from tests.fixtures import course, make_files
from tests.fs import CASE_SENSITIVE, POSIX_MODES
from tests.test_match_early import L, M


def plan_with(entries, gone=None):
    return CoursePlan(course(), None, entries=entries, remote_gone=gone)


def E(status, cat=None, dest=None, target=None, of=None):
    return Entry(Item(M(f"{status}-{cat}.pdf", status + str(cat)), status, target=target, of=of), category=cat, dest=dest)


class Counts(unittest.TestCase):
    def test_mutually_exclusive_and_total(self):
        es = [E("new", "Vorlesung"), E("new", "_neu"), E("updated", "Vorlesung"), E("identical", "Vorlesung"),
              E("suspect_update", "_neu"), E("skipped_ext"), E("ignored"), E("duplicate", of="x"),
              E("dismissed"), E("local_modified"), E("conflict_local_modified", "_neu")]
        es[2].status = "error"
        c = rj.counts(plan_with(es, gone=["a", "b"]))
        self.assertEqual(sum(v for k, v in c.items() if k != "remote_gone"), len(es))
        self.assertEqual((c["new"], c["new_neu"], c["error"], c["updated"], c["remote_gone"]), (1, 1, 1, 0, 2))

    def test_projected(self):
        es = [E("new", "Vorlesung"), E("new", "_neu"), E("updated", "Uebung"), E("suspect_update", "_neu")]
        self.assertEqual(rj.projected(plan_with(es)), {"new": 1, "changed": 1})

    def test_items_and_verbose(self):
        t = L("Vorlesung/04.pdf", "old")
        es = [E("updated", "Vorlesung", "Vorlesung/04.pdf", target=t), E("identical", "Vorlesung", target=t)]
        es[0].item.kind = "name_exact"
        cp = plan_with(es)
        data = rj.report_json({"run_id": "r", "mode": "dry-run"}, [cp], {"algo": {"state": "no_manifest"}}, False)
        items = data["courses"][0]["items"]
        self.assertEqual([i["status"] for i in items], ["updated"])
        self.assertEqual(items[0]["match"], {"kind": "name_exact", "local_path": "Courses/Algo/Vorlesung/04.pdf",
                                             "old_sha256": "old"})
        self.assertEqual(items[0]["dest_path"], "Courses/Algo/Vorlesung/04.pdf")
        verbose = rj.report_json({"run_id": "r"}, [cp], {"algo": {}}, True)
        self.assertEqual(len(verbose["courses"][0]["items"]), 2)
        json.dumps(data)

    def test_write_text(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "reports" / "r.json"
            rj.write_text(p, "x")
            self.assertEqual(p.read_text(encoding="utf-8"), "x")
            if POSIX_MODES:
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o644)
            self.assertEqual(os.listdir(p.parent), ["r.json"])


class Bridge(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()) / "Algo"
        self.addCleanup(shutil.rmtree, self.root.parent)
        make_files(self.root, {"Vorlesung/01.pdf": "1"})

    def test_states_and_baseline(self):
        c = course()
        self.assertEqual(mb.notes_status(c, self.root)["state"], "no_complete_md")
        self.assertIsNone(mb.init_baseline(c, self.root))
        make_files(self.root, {"algo_complete.md": "#"})
        self.assertEqual(mb.notes_status(c, self.root)["state"], "no_manifest")
        self.assertIsNone(mb.init_baseline(c, self.root))
        make_files(self.root, {"Vorlesung/02.pdf": "2"})
        st = mb.notes_status(c, self.root)
        self.assertEqual((st["state"], st["baseline"], st["new"]), ("ok", "bootstrap", 1))
        self.assertIsNone(mb.init_baseline(c, self.root))
        self.assertEqual(mb.notes_status(course(folder="X"), self.root.parent / "X")["state"], "no_folder")

    @unittest.skipUnless(CASE_SENSITIVE, "file system ignores case")
    def test_dirs_and_complete_passed(self):
        make_files(self.root, {"vorlesung/v.pdf": "v", "a_complete.md": "#", "b_complete.md": "#"})
        c = course(dirs={"Vorlesung": "vorlesung"})
        c.complete_md = "b_complete.md"
        self.assertIsNone(mb.init_baseline(c, self.root))
        m = json.loads((self.root / "b_complete.sources.json").read_text(encoding="utf-8"))
        self.assertIn(("vorlesung/v.pdf", "Vorlesung"), [(s["path"], s["category"]) for s in m["sources"]])

    def test_script_missing_is_error_state(self):
        make_files(self.root, {"algo_complete.md": "#"})
        with mock.patch.object(mb, "SCRIPT", self.root / "nope.py"):
            st = mb.notes_status(course(), self.root)
            self.assertEqual(st["state"], "error")
            self.assertTrue(mb.init_baseline(course(), self.root))


if __name__ == "__main__":
    unittest.main()
