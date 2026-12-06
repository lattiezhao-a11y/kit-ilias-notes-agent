"""extract_pdf.py: extract only missing/outdated, --force, --dry-run, same-stem clashes, orphan txt, lazy pypdf import, legacy call style."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import extract_pdf as ep

SCRIPT = Path(ep.__file__)
VENV_PY = Path.home() / ".local/share/ilias-sync/venv/bin/python"


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        for rel in ["01.pdf", "02.pdf", "sub/03.pdf", "_txt/ignored.pdf", "x_img/ignored.pdf"]:
            (self.d / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.d / rel).write_bytes(b"%PDF")
        self.calls = []
        patcher = mock.patch.object(ep, "extract", side_effect=self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake(self, path):
        self.calls.append(path.relative_to(self.d).as_posix())
        return f"text of {path.name}"

    def run_ep(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ep.main([str(self.d), *argv])
        return code, out.getvalue()

    def test_first_run_then_all_skipped(self):
        code, out = self.run_ep()
        self.assertEqual((code, sorted(self.calls)), (0, ["01.pdf", "02.pdf", "sub/03.pdf"]))
        self.assertEqual((self.d / "_txt/03.txt").read_text(encoding="utf-8"), "text of 03.pdf")
        self.calls.clear()
        code, out = self.run_ep()
        self.assertEqual(self.calls, [])
        self.assertIn("skipped 3", out)
        self.assertIn("SKIP 01.pdf（已是最新）", out)

    def test_touched_pdf_or_deleted_txt_only(self):
        self.run_ep()
        self.calls.clear()
        t = (self.d / "_txt/01.txt").stat().st_mtime
        os.utime(self.d / "01.pdf", (t + 10, t + 10))
        (self.d / "_txt/02.txt").unlink()
        code, out = self.run_ep()
        self.assertEqual(sorted(self.calls), ["01.pdf", "02.pdf"])
        self.assertIn("STALE 01.pdf", out)
        self.assertIn("NEW 02.pdf", out)

    def test_force_and_dry_run(self):
        self.run_ep()
        self.calls.clear()
        self.run_ep("--force")
        self.assertEqual(len(self.calls), 3)
        self.calls.clear()
        shutil.rmtree(self.d / "_txt")
        code, out = self.run_ep("--dry-run")
        self.assertEqual((self.calls, (self.d / "_txt").exists()), ([], False))
        self.assertIn("would extract 3", out)

    def test_same_stem_conflict(self):
        (self.d / "Original").mkdir()
        (self.d / "Original/01.pdf").write_bytes(b"%PDF")
        code, out = self.run_ep()
        self.assertIn("WARN 同名 PDF", out)
        self.assertTrue((self.d / "_txt/01.txt").exists())
        self.assertEqual((self.d / "_txt/Original__01.txt").read_text(encoding="utf-8"), "text of 01.pdf")
        self.assertEqual(ep.txt_path_for(self.d / "Original/01.pdf", self.d), self.d / "_txt/Original__01.txt")
        self.assertEqual(ep.txt_path_for(self.d / "01.pdf", self.d), self.d / "_txt/01.txt")

    def test_conflict_name_collision_suffix(self):
        names, _ = ep.txt_names(["c/b/a.pdf", "b__a.pdf", "b/a.pdf", "a.pdf"])
        self.assertEqual(names, {"a.pdf": "a.txt", "b__a.pdf": "b__a.txt", "b/a.pdf": "b__a-2.txt",
                                 "c/b/a.pdf": "b__a-3.txt"})

    def test_hidden_dir_skipped(self):
        (self.d / ".trash").mkdir()
        (self.d / ".trash/x.pdf").write_bytes(b"%PDF")
        self.assertNotIn(".trash/x.pdf", ep.find_pdfs(self.d))

    def test_write_failure_leaves_no_tmp(self):
        with mock.patch.object(ep.os, "replace", side_effect=OSError("disk full")):
            code, _ = self.run_ep()
        self.assertEqual(code, 1)
        self.assertEqual(sorted((self.d / "_txt").glob("*.txt*")), [])

    def test_broken_symlink_pdf_is_fail_not_abort(self):
        self.run_ep()
        (self.d / "zz.pdf").symlink_to(self.d / "missing.pdf")
        (self.d / "_txt/zz.txt").write_text("old")
        code, out = self.run_ep()
        self.assertEqual(code, 1)
        self.assertIn("skipped 3", out)

    def test_orphan_listed_not_deleted_and_custom_outdir(self):
        out_dir = self.d.parent / (self.d.name + "_out")
        self.addCleanup(shutil.rmtree, out_dir, True)
        out_dir.mkdir()
        (out_dir / "gone.txt").write_text("x")
        code, out = self.run_ep(str(out_dir))
        self.assertIn("ORPHAN gone.txt", out)
        self.assertTrue((out_dir / "gone.txt").exists())
        self.assertTrue((out_dir / "01.txt").exists())

    def test_failure_exit_1_and_no_half_txt(self):
        with mock.patch.object(ep, "extract", side_effect=ValueError("broken")):
            code, _ = self.run_ep()
        self.assertEqual(code, 1)
        self.assertEqual(sorted((self.d / "_txt").glob("*.txt*")), [])


class Interpreter(unittest.TestCase):
    def test_system_python_dry_run_ok_and_extract_exit_2(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a.pdf").write_bytes(b"%PDF")
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), t, "--dry-run"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            has = subprocess.run([sys.executable, "-I", "-c", "import pypdf"], capture_output=True).returncode == 0
            if not has:
                for target in (t, str(Path(t) / "a.pdf")):
                    r = subprocess.run([sys.executable, "-I", str(SCRIPT), target], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 2, target)
                    self.assertIn("venv/bin/python", r.stderr)
                self.assertFalse((Path(t) / "_txt").exists())

    @unittest.skipUnless(VENV_PY.exists(), "需要 VENV 里的 pypdf")
    def test_real_pdf_with_venv(self):
        pdf = Path(os.environ.get("REAL_LECTURE_PDF", "/nonexistent.pdf"))  # optional: a real lecture PDF
        if not pdf.exists():
            self.skipTest("本机没有样例讲义")
        r = subprocess.run([str(VENV_PY), "-I", str(SCRIPT), str(pdf)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[p.1]", r.stdout)


if __name__ == "__main__":
    unittest.main()
