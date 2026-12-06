"""source_manifest.py init/status: counted scope, layout categories, new/changed/removed/renamed, _complete.md discovery."""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import manifest_lib as ml
import source_manifest as sm


def put(root: Path, rel: str, data: bytes = b"x") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()) / "Algo"
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root.parent)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sm.main([argv[0], str(self.root), *argv[1:]])
        return code, out.getvalue(), err.getvalue()

    def status(self, *extra):
        code, out, _ = self.cli("status", "--json", *extra)
        self.assertEqual(code, 0)
        return json.loads(out)


class Scope(Base):
    def test_scope_and_categories(self):
        for rel in ["Vorlesung/01.pdf", "Uebung/Original/b1.PDF", "Altklausur/Original/k.pdf", "root.pdf",
                    "Eigene/x.pdf", "_neu/n.pdf", "Vorlesung/_txt/01.pdf", "algo_Vollklausuren_img/i.pdf",
                    "Vorlesung/.hidden.pdf", "Vorlesung/.a.pdf.ilias-tmp", "Vorlesung/note.md", "draw.py"]:
            put(self.root, rel, rel.encode())
        got = {p: v["category"] for p, v in ml.scan(self.root).items()}
        self.assertEqual(got, {"Vorlesung/01.pdf": "Vorlesung", "Uebung/Original/b1.PDF": "Uebung",
                               "Altklausur/Original/k.pdf": "Altklausur", "root.pdf": "其他",
                               "Eigene/x.pdf": "其他"})

    def test_rechnerorganisation_layout(self):
        for rel in ["vorlesung/v.pdf", "uebung/blatt04/u.pdf", "tutor/t.pdf"]:
            put(self.root, rel, rel.encode())
        dirs = {"Vorlesung": "vorlesung", "Uebung": "uebung", "extra": {"tutor": "Uebung"}}
        got = {p: v["category"] for p, v in ml.scan(self.root, dirs).items()}
        self.assertEqual(got, {"vorlesung/v.pdf": "Vorlesung", "uebung/blatt04/u.pdf": "Uebung",
                               "tutor/t.pdf": "Uebung"})
        self.assertEqual(ml.scan(self.root)["vorlesung/v.pdf"]["category"], "Vorlesung")

    def test_symlinks_dotfiles_and_case_insensitive_neu(self):
        put(self.root, "Vorlesung/real.pdf")
        (self.root / "Vorlesung/link.pdf").symlink_to(self.root / "Vorlesung/real.pdf")
        put(self.root, "_Neu/x.pdf")
        put(self.root, "_Neu/.hidden.pdf")
        put(self.root, "_Neu/.y.pdf.ilias-tmp")
        (self.root / "_Neu/l.pdf").symlink_to(self.root / "Vorlesung/real.pdf")
        put(self.root, "algo_complete.md")
        self.assertEqual(list(ml.scan(self.root)), ["Vorlesung/real.pdf"])
        self.cli("init")
        self.assertEqual(self.status()["neu_pending"], 1)

    def test_sorted_by_path(self):
        for rel in ["b.pdf", "a/z.pdf", "A.pdf"]:
            put(self.root, rel)
        self.assertEqual(list(ml.scan(self.root)), sorted(["b.pdf", "a/z.pdf", "A.pdf"]))

    def test_root_level_lecture(self):
        put(self.root, "Vorlesung_SS26.pdf")
        self.assertEqual(ml.scan(self.root)["Vorlesung_SS26.pdf"]["category"], "其他")


class Lifecycle(Base):
    def setUp(self):
        super().setUp()
        put(self.root, "algo_complete.md", b"# n")
        put(self.root, "Vorlesung/01.pdf", b"one")
        put(self.root, "Vorlesung/02.pdf", b"two")
        self.assertEqual(self.cli("init")[0], 0)

    def test_init_then_unchanged(self):
        s = self.status()
        self.assertEqual((s["state"], s["unchanged"], s["stale"], s["baseline"]), ("ok", 2, False, "bootstrap"))
        m = json.loads((self.root / "algo_complete.sources.json").read_text(encoding="utf-8"))
        self.assertEqual({x["mode"] for x in m["sources"]}, {"bootstrap"})

    def test_init_refuses_existing(self):
        code, _, err = self.cli("init")
        self.assertEqual(code, 2)
        self.assertIn("拒绝覆盖", err)

    def test_new_changed_removed_renamed(self):
        put(self.root, "Vorlesung/03.pdf", b"three")
        put(self.root, "Vorlesung/01.pdf", b"one v2")
        (self.root / "Vorlesung/02.pdf").rename(self.root / "Vorlesung/_02.pdf")
        put(self.root, "_neu/x.pdf")
        s = self.status()
        self.assertEqual(s["new"], ["Vorlesung/03.pdf"])
        self.assertEqual([c["path"] for c in s["changed"]], ["Vorlesung/01.pdf"])
        self.assertEqual(s["renamed"], [{"from": "Vorlesung/02.pdf", "to": "Vorlesung/_02.pdf"}])
        self.assertEqual((s["removed"], s["neu_pending"], s["stale"]), ([], 1, True))
        (self.root / "Vorlesung/_02.pdf").unlink()
        self.assertEqual(self.status()["removed"], ["Vorlesung/02.pdf"])

    def test_excluded_entries(self):
        m_path = self.root / "algo_complete.sources.json"
        m = json.loads(m_path.read_text(encoding="utf-8"))
        put(self.root, "Vorlesung/00_orga.pdf", b"orga")
        m["excluded"].append({"path": "Vorlesung/00_orga.pdf", "sha256": ml.sha256_of(self.root / "Vorlesung/00_orga.pdf"),
                              "reason": "r", "recorded": "2026-12-05"})
        m_path.write_text(json.dumps(m))
        s = self.status()
        self.assertEqual((s["excluded"], s["new"], s["stale"]), (1, [], False))
        put(self.root, "Vorlesung/00_orga.pdf", b"orga v2")
        self.assertEqual(self.status()["new"], ["Vorlesung/00_orga.pdf"])

    def test_text_output(self):
        put(self.root, "Vorlesung/03.pdf", b"three")
        code, out, _ = self.cli("status")
        self.assertIn("新增 1", out)
        self.assertIn("new: Vorlesung/03.pdf", out)


class CompleteDiscovery(Base):
    def test_no_complete_md(self):
        self.assertEqual(self.status()["state"], "no_complete_md")
        self.assertEqual(self.cli("init")[0], 2)

    def test_no_manifest(self):
        put(self.root, "algo_complete.md")
        self.assertEqual(self.status()["state"], "no_manifest")

    def test_backup_and_subdir_ignored(self):
        put(self.root, "algo_complete.md")
        put(self.root, "algo_complete.backup.md")
        put(self.root, "Altklausur/Aufgabe/Altklausur_2023-2025_complete.md")
        self.assertEqual(self.status()["complete_md"], "algo_complete.md")

    def test_multiple_require_explicit(self):
        put(self.root, "analysis1_complete.md")
        put(self.root, "analysis2_complete.md")
        code, _, err = self.cli("status")
        self.assertEqual(code, 2)
        self.assertIn("--complete", err)
        self.assertEqual(self.status("--complete", "analysis2_complete.md")["complete_md"], "analysis2_complete.md")
        self.assertEqual(self.cli("status", "--complete", "nope.md")[0], 2)

    def test_bad_inputs(self):
        put(self.root, "algo_complete.md")
        for bad in ["{", "", "[]", '{"Vorlesung": 1}', '{"extra": []}', '{"vorlesung": "v"}', '{"Uebung": ""}',
                    '{"Uebung": "."}', '{"Uebung": "../x"}', '{"extra": {"tutor": "Tutor"}}']:
            with self.subTest(dirs=bad):
                self.assertEqual(self.cli("status", "--dirs", bad)[0], 2)
        for f in ["notes.txt", ".algo_complete.md", "sub/x.md"]:
            put(self.root, f)
        for bad in ["", "notes.txt", ".algo_complete.md", "sub/x.md"]:
            with self.subTest(complete=bad):
                self.assertEqual(self.cli("status", "--complete", bad)[0], 2)
        put(self.root, ".hidden_complete.md")
        self.assertEqual(self.status()["complete_md"], "algo_complete.md")
        for bad in ['{"schema": true, "sources": [], "excluded": []}',
                    '{"schema": 1, "sources": [{"path": "", "sha256": "a"}], "excluded": []}',
                    '{"schema": 1, "sources": [], "excluded": [{"path": "p", "sha256": ""}]}']:
            (self.root / "algo_complete.sources.json").write_text(bad)
            self.assertEqual(self.cli("status")[0], 2, bad)
        (self.root / "algo_complete.sources.json").write_text("{")
        self.assertEqual(self.cli("status")[0], 2)
        self.assertEqual(sm.main(["status", str(self.root / "missing")]), 2)


if __name__ == "__main__":
    unittest.main()
