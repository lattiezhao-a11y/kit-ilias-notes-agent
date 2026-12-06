"""Integration: apply (placement/backup/_txt, idempotence, write whitelist, backup failure, second run on the same day, bulk protection,
no re-import after deletion, local change + remote change, manifest baseline, annotation protection, txt retention, TOCTOU)."""
import json
import os
import unittest

from isync import apply as ap
from tests.fixtures import ARCHIVE_DIR, REPORT_DIR, ALGO_TABLE, make_files, tree_hash
from tests.test_e2e_dryrun import BASE, E2EBase

APPLY_TABLE = ALGO_TABLE.replace('mode = "dry-run"', 'mode = "apply"')


class Apply(E2EBase):
    def setUp(self):
        super().setUp()
        (self.vault / ".claude/skills/ilias-sync/courses/WS2026.toml").write_text(APPLY_TABLE, encoding="utf-8")
        make_files(self.vault / "Courses/Algo", {"Vorlesung/_txt/04_hashing.txt": "old text", "Vorlesung/_txt/01_intro.txt": "t"})

    def state(self):
        return json.loads((self.mirror / "state/state.json").read_text(encoding="utf-8"))

    def test_i2_i3_i4_i17_apply_then_idempotent(self):
        before = tree_hash(self.vault)
        code, out, err = self.sync()
        self.assertEqual(code, 0, err)
        algo = self.vault / "Courses/Algo"
        self.assertEqual((algo / "Vorlesung/04_hashing.pdf").read_text(encoding="utf-8"), "new hashing")
        backups = list((self.vault / (ARCHIVE_DIR + "Algo/Vorlesung")).glob("04_hashing__*.pdf"))
        self.assertEqual([b.read_text(encoding="utf-8") for b in backups], ["old hashing"])
        self.assertFalse((algo / "Vorlesung/_txt/04_hashing.txt").exists())
        self.assertTrue((algo / "Vorlesung/_txt/01_intro.txt").exists())
        self.assertEqual((algo / "Uebung/Original/blatt_13.pdf").read_text(encoding="utf-8"), "b")
        self.assertEqual((algo / "_neu/probe.pdf").read_text(encoding="utf-8"), "p")
        self.assertFalse((algo / "Vorlesung/.x.pdf.ilias-tmp").exists())
        self.assertTrue((algo / "algo_complete.sources.json").exists())
        m = json.loads((algo / "algo_complete.sources.json").read_text(encoding="utf-8"))
        self.assertNotIn("Vorlesung/14_strings.pdf", [s["path"] for s in m["sources"]])
        after = tree_hash(self.vault)
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        allowed = ("Courses/Algo/Vorlesung/", "Courses/Algo/Uebung/Original/", "Courses/Algo/_neu/",
                   ARCHIVE_DIR + "Algo/", REPORT_DIR, "Courses/Algo/algo_complete.sources.json")
        self.assertEqual([k for k in changed if not k.startswith(allowed)], [])
        st = self.state()["courses"]["algo"]
        self.assertEqual(st["provenance"][f"{BASE}/Folien/01_intro.pdf"]["via"], "identical")
        _, data = self.report(out)
        self.assertEqual(data["mode"], "apply")
        snapshot = tree_hash(self.vault, skip=REPORT_DIR)
        code, out, _ = self.sync()
        c = self.report(out)[1]["courses"][0]["counts"]
        self.assertEqual((code, c["new"], c["updated"], c["new_neu"]), (0, 0, 0, 0))
        self.assertEqual(tree_hash(self.vault, skip=REPORT_DIR), snapshot)

    def test_i8_bulk_guard_and_confirm(self):
        files = {f"{BASE}/Folien/{i:02d}.pdf": f"new{i}" for i in range(7)}
        make_files(self.mirror / "pferd", files)
        make_files(self.vault / "Courses/Algo", {f"Vorlesung/{i:02d}.pdf": f"old{i}" for i in range(7)})
        rep = json.loads(self.env["FAKE_PFERD_REPORT"])
        rep["known"] += list(files)
        self.env["FAKE_PFERD_REPORT"] = json.dumps(rep)
        code, out, _ = self.sync()
        self.assertEqual(self.report(out)[1]["courses"][0]["downgraded_reason"], "bulk_update_guard")
        self.assertEqual((self.vault / "Courses/Algo/Vorlesung/00.pdf").read_text(encoding="utf-8"), "old0")
        self.sync("--confirm-bulk-update", "algo")
        self.assertEqual((self.vault / "Courses/Algo/Vorlesung/00.pdf").read_text(encoding="utf-8"), "new0")

    def test_i12_deleted_neu_not_reimported(self):
        self.sync()
        (self.vault / "Courses/Algo/_neu/probe.pdf").unlink()
        code, out, _ = self.sync()
        self.assertFalse((self.vault / "Courses/Algo/_neu/probe.pdf").exists())
        self.assertEqual(self.report(out)[1]["courses"][0]["counts"]["dismissed"], 1)

    def test_i13_i19_local_annotation(self):
        self.sync()
        local = self.vault / "Courses/Algo/Vorlesung/04_hashing.pdf"
        local.write_text("annotated")
        code, out, _ = self.sync()
        self.assertEqual((local.read_text(encoding="utf-8"), self.report(out)[1]["courses"][0]["counts"]["local_modified"]), ("annotated", 1))
        (self.mirror / "pferd" / BASE / "Folien/04_hashing.pdf").write_text("newer hashing")
        code, out, _ = self.sync()
        self.assertEqual(local.read_text(encoding="utf-8"), "annotated")
        self.assertEqual(self.report(out)[1]["courses"][0]["counts"]["conflict_local_modified"], 1)
        self.assertEqual(list((self.vault / "Courses/Algo/_neu").glob("*04_hashing*"))[0].read_text(encoding="utf-8"), "newer hashing")

    def test_i6_backup_failure_keeps_local(self):
        arch = self.vault / (ARCHIVE_DIR + "Algo")
        arch.mkdir(parents=True)
        os.chmod(arch, 0o500)
        self.addCleanup(os.chmod, arch, 0o700)
        code, out, _ = self.sync()
        self.assertEqual(code, 3)
        self.assertEqual((self.vault / "Courses/Algo/Vorlesung/04_hashing.pdf").read_text(encoding="utf-8"), "old hashing")
        md, data = self.report(out)
        self.assertEqual(data["courses"][0]["counts"]["error"], 1)
        self.assertIn("❌ 错误", md)

    def test_i7_same_day_second_backup(self):
        self.sync()
        (self.mirror / "pferd" / BASE / "Folien/04_hashing.pdf").write_text("v3")
        st = self.state()
        self.sync()
        backups = sorted(p.read_text(encoding="utf-8") for p in (self.vault / (ARCHIVE_DIR + "Algo/Vorlesung")).glob("04_hashing__*"))
        self.assertEqual(backups, ["new hashing", "old hashing"])
        self.assertIsNotNone(st)

    def test_txt_kept_when_stem_shared(self):
        make_files(self.vault / "Courses/Algo", {"Vorlesung/alt/04_hashing.pdf": "intro"})
        code, out, _ = self.sync()
        self.assertTrue((self.vault / "Courses/Algo/Vorlesung/_txt/04_hashing.txt").exists())
        item = next(i for i in self.report(out)[1]["courses"][0]["items"] if i["status"] == "updated")
        self.assertEqual(item["txt_kept"], ["Courses/Algo/Vorlesung/_txt/04_hashing.txt"])

    def test_shared_txt_rule_matches_extract_pdf(self):
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location(
            "extract_pdf", Path(ap.__file__).parents[3] / "course-consolidate/scripts/extract_pdf.py")
        ep = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ep)
        for pdfs in (["a.pdf", "b/a.pdf", "c/b/a.pdf", "b__a.pdf"], ["x/1.pdf", "y/1.pdf", "1.pdf"]):
            self.assertEqual(ap.txt_names(pdfs), ep.txt_names(pdfs)[0])


if __name__ == "__main__":
    unittest.main()
