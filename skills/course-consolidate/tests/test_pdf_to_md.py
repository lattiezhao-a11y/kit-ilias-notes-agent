"""pdf_to_md.py: convert only missing/outdated, naming consistent with extract_pdf, skip _md, poll MinerU until a result arrives."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pdf_to_md as pm


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        for rel in ["01.pdf", "sub/02.pdf", "Original/01.pdf", "_md/ignored.pdf", "_txt/ignored.pdf",
                    "_neu/x.pdf", "Tutorium/t1.pdf"]:
            (self.d / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.d / rel).write_bytes(b"%PDF")
        self.calls = []
        lock = mock.patch.dict(os.environ, {"PDF_TO_MD_LOCK": str(self.d / "lock")})
        lock.start()
        self.addCleanup(lock.stop)
        for name, kw in (("convert", {"side_effect": self.fake}), ("mineru_bin", {"return_value": "mineru"})):
            patcher = mock.patch.object(pm, name, **kw)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fake(self, path, timeout, pages="all"):
        self.calls.append(path.relative_to(self.d).as_posix() + ("" if pages == "all" else f"[{pages}]"))
        return f"<!-- page 1 of 1 -->\n# {path.name} {pages}"

    def run_pm(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pm.main([str(self.d), *argv])
        return code, out.getvalue()

    def test_first_run_then_skip_then_stale(self):
        code, out = self.run_pm()
        self.assertEqual((code, sorted(self.calls)), (0, ["01.pdf", "Original/01.pdf", "Tutorium/t1.pdf", "sub/02.pdf"]))
        self.assertTrue((self.d / "_md/01.md").exists())
        self.assertTrue((self.d / "Original/_md/01.md").exists())
        self.assertTrue((self.d / "Tutorium/_md/t1.md").exists())
        self.assertEqual(pm.md_path_for(self.d / "sub/02.pdf"), self.d / "sub/_md/02.md")
        self.calls.clear()
        t = (self.d / "sub/_md/02.md").stat().st_mtime
        os.utime(self.d / "sub/02.pdf", (t + 10, t + 10))
        code, out = self.run_pm()
        self.assertEqual(self.calls, ["sub/02.pdf"])
        self.assertIn("STALE sub/02.pdf", out)
        self.assertIn("skipped 3", out)
        (self.d / "sub/_md/gone.md").write_text("x")
        code, out = self.run_pm()
        self.assertIn("ORPHAN sub/_md/gone.md", out)
        self.assertTrue((self.d / "sub/_md/gone.md").exists())

    def test_dry_run_writes_nothing(self):
        code, out = self.run_pm("--dry-run")
        self.assertEqual((code, self.calls), (0, []))
        self.assertFalse((self.d / "_md/01.md").exists())
        self.assertIn("would convert 4", out)

    def test_big_reference_skipped_big_exercise_chunked(self):
        (self.d / "Vorlesung").mkdir()
        (self.d / "Vorlesung/Intel-SDM-Manual.pdf").write_bytes(b"%PDF")
        big = {"Intel-SDM-Manual.pdf": 1772, "t1.pdf": 250}
        with mock.patch.object(pm, "page_count", side_effect=lambda p: big.get(p.name, 10)), \
                mock.patch.object(pm, "MAX_PAGES", 200), mock.patch.object(pm, "CHUNK_PAGES", 100):
            code, out = self.run_pm("--dry-run")
            self.assertIn("BIG Vorlesung/Intel-SDM-Manual.pdf（1772 页", out)
            self.assertIn("NEW Tutorium/t1.pdf", out)
            self.assertIn("too big 1", out)
            code, out = self.run_pm()
            self.assertEqual(code, 0)
            self.assertNotIn("Vorlesung/Intel-SDM-Manual.pdf", self.calls)
            self.assertEqual([c for c in self.calls if c.startswith("Tutorium")],
                             ["Tutorium/t1.pdf[1-100]", "Tutorium/t1.pdf[101-200]", "Tutorium/t1.pdf[201-250]"])
            md = (self.d / "Tutorium/_md/t1.md").read_text(encoding="utf-8")
            self.assertLess(md.index("1-100"), md.index("201-250"))
            self.assertFalse((self.d / "Tutorium/_md/.t1.parts").exists())
            self.calls.clear()
            code, out = self.run_pm("--force")
            self.assertIn("Vorlesung/Intel-SDM-Manual.pdf[1-100]", self.calls)

    def test_is_exam_material(self):
        for rel, want in (("Altklausur/Original/k.pdf", True), ("Uebung/Original/Blatt1.pdf", True),
                          ("Vorlesung/Skript_Analysis.pdf", True), ("Vorlesung/VL_05_Nerode.pdf", True),
                          ("Vorlesung/2020-Intel-x86-SDM-V3.pdf", False), ("Vorlesung/Lecture_Handbuch.pdf", False),
                          ("Vorlesung/paper.pdf", False)):
            self.assertEqual(pm.is_exam_material(rel), want, rel)

    def test_stale_reconversion_archives_old_md_and_images(self):
        self.run_pm()
        img = self.d / "sub/_md/02_img"
        img.mkdir()
        (img / "p001_b1.png").write_bytes(b"old")
        t = (self.d / "sub/_md/02.md").stat().st_mtime
        os.utime(self.d / "sub/02.pdf", (t + 10, t + 10))
        arch = self.d / "arch"
        with mock.patch.object(pm, "ARCHIVE_ROOT", arch):
            code, out = self.run_pm()
        self.assertEqual(code, 0)
        day = __import__("time").strftime("%Y-%m-%d")
        old = arch / self.d.name / "sub/_md" / f"02__{day}.md"
        self.assertTrue(old.exists())
        self.assertEqual((arch / self.d.name / "sub/_md" / f"02_img__{day}" / "p001_b1.png").read_bytes(), b"old")
        self.assertTrue((self.d / "sub/_md/02.md").exists())
        self.assertFalse(img.exists())

    def test_failure_exit_1_no_partial_file(self):
        pm.convert.side_effect = pm.MinerUError("boom")
        code, _ = self.run_pm()
        self.assertEqual(code, 1)
        self.assertEqual(sorted(self.d.rglob("_md/*.md*")), [])


class LockRecheck(unittest.TestCase):
    def test_skip_if_converted_while_waiting(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"PDF_TO_MD_LOCK": f"{t}/lock"}):
            src, dst = Path(t) / "a.pdf", Path(t) / "_md/a.md"
            src.write_bytes(b"%PDF")

            @contextlib.contextmanager
            def lock():  # simulates: another process finished the md while waiting for the lock
                dst.parent.mkdir(exist_ok=True)
                dst.write_text("done")
                yield
            with mock.patch.object(pm, "conversion_lock", lock), mock.patch.object(pm, "convert") as conv, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pm._process("a.pdf", src, dst, False, False, 10), "SKIP")
            conv.assert_not_called()


class MultiTarget(unittest.TestCase):
    def test_two_courses_one_lock(self):
        with tempfile.TemporaryDirectory() as t:
            for rel in ["A/V/1.pdf", "B/2.pdf"]:
                (Path(t) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(t) / rel).write_bytes(b"%PDF")
            env = {"PDF_TO_MD_LOCK": f"{t}/lock"}
            with mock.patch.object(pm, "convert", return_value="md"), \
                    mock.patch.object(pm, "mineru_bin", return_value="m"), mock.patch.dict(os.environ, env):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(pm.main([f"{t}/A", f"{t}/B"]), 0)
            self.assertTrue((Path(t) / "A/V/_md/1.md").exists())
            self.assertTrue((Path(t) / "B/_md/2.md").exists())
            self.assertIn("===== ", out.getvalue())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(pm.main([f"{t}/A", f"{t}/nope"]), 2)


class Handout(unittest.TestCase):
    def test_handout_skipped_only_when_full_version_exists(self):
        with tempfile.TemporaryDirectory() as t:
            for rel in ["Übung 01.pdf", "Übung 01 (Handout).pdf", "Übung 02 (Handout).pdf", "x/Übung 01 (Handout).pdf"]:
                (Path(t) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(t) / rel).write_bytes(b"%PDF")
            self.assertEqual(pm.find_pdfs(Path(t)), ["x/Übung 01 (Handout).pdf", "Übung 01.pdf", "Übung 02 (Handout).pdf"])


class Polling(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        self.pdf = self.d / "a.pdf"
        self.pdf.write_bytes(b"%PDF")
        for name, kw in (("mineru_bin", {"return_value": "mineru"}), ("ensure_server", {})):
            patcher = mock.patch.object(pm, name, **kw)
            patcher.start()
            self.addCleanup(patcher.stop)

    def script(self, replies):
        """replies: (exit, output, whether a file is written) for each parse call."""
        it = iter(replies)

        def run(args, timeout):
            code, out, write = next(it)
            if write:
                Path(args[args.index("-o") + 1]).write_text("<!-- page 1 of 2 -->\nok", encoding="utf-8")
            self.assertIn("--pages", args)
            self.assertEqual(args[args.index("--pages") + 1], "all")
            return code, out
        return mock.patch.object(pm, "_run", side_effect=run)

    def test_waits_until_written(self):
        sleeps = []
        with self.script([(1, "Error: Local parse-server is not ready.", False),
                          (1, "Parse still in progress after 60s (tier=basic).", False),
                          (0, "Written to x", True)]):
            text = pm.convert(self.pdf, sleep=sleeps.append)
        self.assertEqual((text, len(sleeps)), ("<!-- page 1 of 2 -->\nok", 2))

    def test_server_died_is_restarted(self):
        with self.script([(1, "Error: Local mineru server is not running.", False), (0, "Written", True)]):
            self.assertEqual(pm.convert(self.pdf, sleep=lambda s: None), "<!-- page 1 of 2 -->\nok")
        self.assertEqual(pm.ensure_server.call_count, 2)

    def test_real_error_not_retried(self):
        with self.script([(1, "Error: file is encrypted", False)]):
            with self.assertRaisesRegex(pm.MinerUError, "encrypted"):
                pm.convert(self.pdf, sleep=lambda s: None)

    def test_timeout(self):
        ticks = iter([0, 10, 20])
        with self.script([(1, "Parse still in progress", False)] * 3):
            with self.assertRaisesRegex(pm.MinerUError, "超时"):
                pm.convert(self.pdf, timeout=15, sleep=lambda s: None, clock=lambda: next(ticks))


class Binary(unittest.TestCase):
    def test_missing_binary_falls_back_to_text(self):
        self.addCleanup(setattr, pm, "USE_FALLBACK", False)
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"MINERU_BIN": f"{t}/nope", "PDF_TO_MD_LOCK": f"{t}/lock", "PDF_TO_MD_RUNNING": f"{t}/run"}):
            (Path(t) / "a.pdf").write_bytes(b"%PDF")   # broken: the text fallback cannot read it either
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                self.assertEqual(pm.main([t]), 1)
            self.assertIn("MinerU", out.getvalue())
            self.assertIn("FAIL a.pdf", err.getvalue())
            self.assertFalse((Path(t) / "_md" / "a.md").exists())


class Images(unittest.TestCase):
    TEXT = ("<!-- page 2 of 3 -->\n![Image block](doc:ab12/tier:basic/page:2/block:10)\n"
            "x ![Chart block](doc:ab12/tier:basic/page:12/block:3) y\n![keep](other.png)\n")

    def test_export_and_rewrite(self):
        with tempfile.TemporaryDirectory() as t:
            md = Path(t) / "_md" / "VL 01.md"
            calls = []

            def read(loc, out):
                calls.append((loc, out.name))
                out.write_bytes(b"png")
                return True
            text, ok, bad = pm.export_images(self.TEXT, md, read)
            self.assertEqual((ok, bad), (2, 0))
            self.assertIn("![Image block](<VL 01_img/p002_b10.png>)", text)
            self.assertIn("![Chart block](<VL 01_img/p012_b3.png>)", text)
            self.assertIn("![keep](other.png)", text)
            self.assertEqual(calls[0], ("doc:ab12/tier:basic/page:2/block:10", "p002_b10.png"))
            self.assertTrue((Path(t) / "_md" / "VL 01_img" / "p012_b3.png").exists())
            # already exported ones are not read again
            calls.clear()
            pm.export_images(self.TEXT, md, read)
            self.assertEqual(calls, [])
            # after a re-parse (overwrite=True) an old image of the same name must be overwritten
            (Path(t) / "_md" / "VL 01_img" / "p002_b10.png").write_bytes(b"old")
            pm.export_images(self.TEXT, md, read, overwrite=True)
            self.assertEqual(len(calls), 2)
            self.assertEqual((Path(t) / "_md" / "VL 01_img" / "p002_b10.png").read_bytes(), b"png")

    def test_failure_keeps_placeholder(self):
        with tempfile.TemporaryDirectory() as t:
            text, ok, bad = pm.export_images(self.TEXT, Path(t) / "a.md", lambda loc, out: False)
            self.assertEqual((ok, bad), (0, 2))
            self.assertEqual(text, self.TEXT)

    def test_images_only_backfill(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a.pdf").write_bytes(b"%PDF")
            (Path(t) / "_md").mkdir()
            (Path(t) / "_md/a.md").write_text(self.TEXT, encoding="utf-8")

            def read(loc, out):
                out.write_bytes(b"png")
                return True
            with mock.patch.object(pm, "_read_image", side_effect=read), \
                    mock.patch.object(pm, "mineru_bin", return_value="m"), mock.patch.object(pm, "convert") as conv:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(pm.main([t, "--images-only", "--dry-run"]), 0)
                    self.assertIn("would export 2", out.getvalue())
                    self.assertEqual(pm.main([t, "--images-only"]), 0)
                conv.assert_not_called()
            self.assertIn("(<a_img/p002_b10.png>)", (Path(t) / "_md/a.md").read_text(encoding="utf-8"))
            self.assertNotIn("doc:", (Path(t) / "_md/a.md").read_text(encoding="utf-8"))

    def test_convert_exports_images(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"PDF_TO_MD_LOCK": f"{t}/lock"}):
            (Path(t) / "a.pdf").write_bytes(b"%PDF")

            def read(loc, out):
                out.write_bytes(b"png")
                return True
            with mock.patch.object(pm, "convert", return_value=self.TEXT), mock.patch.object(pm, "_read_image", side_effect=read), \
                    mock.patch.object(pm, "mineru_bin", return_value="m"), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(pm.main([t]), 0)
            self.assertIn("图 2", out.getvalue())
            self.assertTrue((Path(t) / "_md/a_img/p002_b10.png").exists())


if __name__ == "__main__":
    unittest.main()
