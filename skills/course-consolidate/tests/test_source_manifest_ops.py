"""source_manifest.py record/exclude/resolve/find-old: recording resets staleness, exclusion, outlets for renames and deletions, finding the old version."""
import contextlib
import io
import json
import os
import unittest

import manifest_lib as ml
import source_manifest as sm
from tests.test_source_manifest import Base, put


class Ops(Base):
    def setUp(self):
        super().setUp()
        put(self.root, "algo_complete.md", b"# n")
        put(self.root, "Vorlesung/01.pdf", b"one")
        put(self.root, "Vorlesung/02.pdf", b"two")
        self.assertEqual(self.cli("init")[0], 0)
        self.mpath = self.root / "algo_complete.sources.json"

    def manifest(self):
        return json.loads(self.mpath.read_text(encoding="utf-8"))

    def test_record_new_and_changed_back_to_zero(self):
        put(self.root, "Vorlesung/03.pdf", b"three")
        put(self.root, "Vorlesung/01.pdf", b"one v2")
        self.assertTrue(self.status()["stale"])
        code, _, _ = self.cli("record", "--files", "Vorlesung/03.pdf", "Vorlesung/01.pdf",
                              "--sections", "## 3. Hashing", "--mode", "full")
        self.assertEqual(code, 0)
        s = self.status()
        self.assertEqual((s["stale"], s["unchanged"], s["baseline"]), (False, 3, "consolidate"))
        e = {x["path"]: x for x in self.manifest()["sources"]}["Vorlesung/03.pdf"]
        self.assertEqual((e["mode"], e["sections"], e["category"]), ("full", ["## 3. Hashing"], "Vorlesung"))

    def test_record_keeps_sections_when_not_given(self):
        self.cli("record", "--files", "Vorlesung/01.pdf", "--sections", "## A")
        put(self.root, "Vorlesung/01.pdf", b"one v3")
        self.cli("record", "--files", "Vorlesung/01.pdf")
        e = {x["path"]: x for x in self.manifest()["sources"]}["Vorlesung/01.pdf"]
        self.assertEqual((e["sections"], e["mode"]), (["## A"], "incremental"))

    def test_record_rejects_out_of_scope(self):
        put(self.root, "_neu/x.pdf")
        for rel in ["_neu/x.pdf", "Vorlesung/missing.pdf", "algo_complete.md"]:
            with self.subTest(rel=rel):
                self.assertEqual(self.cli("record", "--files", rel)[0], 2)

    def test_exclude_then_not_pending_and_record_reincludes(self):
        put(self.root, "Vorlesung/00_orga.pdf", b"orga")
        self.assertEqual(self.cli("exclude", "--file", "Vorlesung/00_orga.pdf", "--reason", "用户确认不纳入")[0], 0)
        s = self.status()
        self.assertEqual((s["excluded"], s["stale"]), (1, False))
        self.cli("record", "--files", "Vorlesung/00_orga.pdf")
        self.assertEqual(self.manifest()["excluded"], [])

    def test_resolve_prune_and_renames(self):
        (self.root / "Vorlesung/01.pdf").rename(self.root / "Vorlesung/_01.pdf")
        (self.root / "Vorlesung/02.pdf").unlink()
        code, out, _ = self.cli("resolve", "--prune-removed", "--apply-renames", "--dry-run")
        self.assertIn("（预览）改名", out)
        self.assertTrue(self.status()["stale"])
        self.cli("resolve", "--prune-removed", "--apply-renames")
        s = self.status()
        self.assertEqual((s["stale"], s["unchanged"]), (False, 1))
        m = self.manifest()
        self.assertEqual([x["path"] for x in m["removed_log"]], ["Vorlesung/02.pdf"])
        self.assertEqual([x["path"] for x in m["sources"]], ["Vorlesung/_01.pdf"])

    def test_renames_keep_recorded_and_sections(self):
        m = self.manifest()
        m["sources"][0].update(recorded="2026-01-01", sections=["## 1. Intro"])
        self.mpath.write_text(json.dumps(m))
        (self.root / "Vorlesung/01.pdf").rename(self.root / "Vorlesung/_01.pdf")
        (self.root / "Vorlesung/02.pdf").unlink()
        self.cli("resolve", "--prune-removed")
        m = self.manifest()
        self.assertEqual(set(m["removed_log"][0]), {"path", "sha256", "removed"})
        self.assertEqual(self.status()["renamed"], [{"from": "Vorlesung/01.pdf", "to": "Vorlesung/_01.pdf"}])
        self.cli("resolve", "--apply-renames")
        e = self.manifest()["sources"][0]
        self.assertEqual((e["path"], e["recorded"], e["sections"]), ("Vorlesung/_01.pdf", "2026-01-01", ["## 1. Intro"]))
        before = self.mpath.read_text(encoding="utf-8")
        self.assertIn("无需处理", self.cli("resolve", "--prune-removed", "--apply-renames")[1])
        self.assertEqual(self.mpath.read_text(encoding="utf-8"), before)

    def test_only_renames_adds_no_removed_log(self):
        (self.root / "Vorlesung/01.pdf").rename(self.root / "Vorlesung/_01.pdf")
        self.cli("resolve", "--prune-removed", "--apply-renames")
        self.assertNotIn("removed_log", self.manifest())

    def test_mixed_files_leave_manifest_untouched(self):
        before = self.mpath.read_text(encoding="utf-8")
        put(self.root, "Vorlesung/01.pdf", b"changed")
        self.assertEqual(self.cli("record", "--files", "Vorlesung/01.pdf", "Vorlesung/nope.pdf")[0], 2)
        self.assertEqual(self.mpath.read_text(encoding="utf-8"), before)

    def test_relative_course_path_find_old(self):
        vault = self.root.parent
        courses = vault / "Courses"
        courses.mkdir()
        self.root.rename(courses / "Algo")
        self.root = courses / "Algo"
        put(vault / "ForAgent" / "归档" / "ilias_旧版" / "Algo", "Vorlesung/x.pdf", b"one")
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        for here, arg in [(self.root, "."), (courses, "Algo"), (self.root / "Vorlesung", "../")]:
            os.chdir(here)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(sm.main(["find-old", arg, "Vorlesung/01.pdf"]), 0)
            self.assertTrue(out.getvalue().strip().endswith("ilias_旧版/Algo/Vorlesung/x.pdf"), (here, arg))

    def test_all_subcommands_need_complete_when_multiple(self):
        put(self.root, "other_complete.md")
        for argv in [("record", "--files", "Vorlesung/01.pdf"), ("exclude", "--file", "Vorlesung/01.pdf", "--reason", "r"),
                     ("resolve", "--prune-removed"), ("find-old", "Vorlesung/01.pdf"), ("status",), ("init",)]:
            with self.subTest(cmd=argv[0]):
                self.assertEqual(self.cli(*argv)[0], 2)
                self.assertEqual(self.cli(*argv, "--complete", "algo_complete.md")[0],
                                 2 if argv[0] == "init" else 0)

    def test_resolve_needs_a_flag(self):
        self.assertEqual(self.cli("resolve")[0], 2)

    def test_find_old_hits_after_rename(self):
        archive = self.root.parent / "archive"
        put(archive, "Vorlesung/01__2026-12-03.pdf", b"one")
        put(archive, "Vorlesung/other.pdf", b"zzz")
        (self.root / "Vorlesung/01.pdf").rename(self.root / "Vorlesung/_01.pdf")
        self.cli("resolve", "--apply-renames")
        put(self.root, "Vorlesung/_01.pdf", b"one v2")
        code, out, _ = self.cli("find-old", "Vorlesung/_01.pdf", "--archive", str(archive))
        self.assertEqual((code, out.strip()), (0, (archive / "Vorlesung/01__2026-12-03.pdf").as_posix()))
        self.assertEqual(self.cli("find-old", "Vorlesung/02.pdf", "--archive", str(archive))[1], "")
        self.assertEqual(self.cli("find-old", "Vorlesung/nope.pdf", "--archive", str(archive))[0], 2)

    def test_find_old_default_archive_location(self):
        vault = self.root.parent
        put(vault / "ForAgent" / "归档" / "ilias_旧版" / "Algo", "Vorlesung/x.pdf", b"one")
        self.root.rename(vault / "Courses_tmp")
        courses = vault / "Courses"
        courses.mkdir()
        (vault / "Courses_tmp").rename(courses / "Algo")
        self.root = courses / "Algo"
        out = self.cli("find-old", "Vorlesung/01.pdf")[1]
        self.assertTrue(out.strip().endswith("ilias_旧版/Algo/Vorlesung/x.pdf"))

    def test_no_manifest_and_multiple_complete(self):
        self.mpath.unlink()
        self.assertEqual(self.cli("record", "--files", "Vorlesung/01.pdf")[0], 2)
        put(self.root, "other_complete.md")
        self.assertEqual(self.cli("exclude", "--file", "Vorlesung/01.pdf", "--reason", "r")[0], 2)
        self.assertEqual(self.cli("init", "--complete", "other_complete.md")[0], 0)
        self.assertEqual(self.cli("record", "--complete", "other_complete.md", "--files", "Vorlesung/01.pdf")[0], 0)
        self.assertEqual(ml.load(self.root / "other_complete.sources.json")["baseline"], "consolidate")


if __name__ == "__main__":
    unittest.main()
