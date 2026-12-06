"""md_convert.py: start background PDF-to-Markdown conversion after a sync (count files, nothing to do means no start, errors do not break the sync)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from isync import md_convert, portable


class Start(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        (self.d / "A").mkdir()
        (self.d / "B").mkdir()
        self.script = self.d / "pdf_to_md.py"
        self.script.write_text("")
        self.spawned = []

    def popen(self, args, **kw):
        self.spawned.append((args, kw))

    def run_with(self, stdout, code=0):
        def run(args, **kw):
            self.assertIn("--dry-run", args)
            return subprocess.CompletedProcess(args, code, stdout, "boom" if code else "")
        return run

    def test_counts_and_spawns_detached(self):
        out = "would convert 3 (new 3 ...)\nwould convert 2 (new 2 ...)\n"
        msg = md_convert.start([self.d / "A", self.d / "B", self.d / "gone"], self.d / "log/x.log",
                               self.script, self.run_with(out), self.popen, which=lambda _: None)
        self.assertIn("后台转换 5 份", msg)
        args, kw = self.spawned[0]
        self.assertEqual(args[-2:], [str(self.d / "A"), str(self.d / "B")])
        for k, v in portable.detached().items():
            self.assertEqual(kw[k], v)
        self.assertTrue((self.d / "log/x.log").exists())

    def test_uses_systemd_run_with_memory_cap(self):
        log = self.d / "log/2026-12-01_155025_pdf_to_md.log"
        msg = md_convert.start([self.d / "A"], log, self.script, self.run_with("would convert 4"), self.popen,
                               which=lambda _: "/usr/bin/systemd-run")
        self.assertIn("独立后台服务转换 4 份", msg)
        args, kw = self.spawned[0]
        self.assertEqual(args[:2], ["/usr/bin/systemd-run", "--user"])
        self.assertIn("--unit=ilias-pdf2md-2026-12-01_155025_pdf_to_md", args)
        self.assertIn(f"MemoryHigh={md_convert.MEMORY_HIGH}", args)
        self.assertIn(f"StandardOutput=append:{log}", args)
        self.assertEqual(args[-1], str(self.d / "A"))
        self.assertNotIn("start_new_session", kw)

    def test_archive_dir_passed(self):
        md_convert.start([self.d / "A"], self.d / "x.log", self.script, self.run_with("would convert 1"), self.popen,
                         which=lambda _: None, archive=self.d / "arch")
        args, _ = self.spawned[0]
        self.assertEqual(args[-2:], ["--archive-dir", str(self.d / "arch")])

    def test_nothing_pending_no_spawn(self):
        msg = md_convert.start([self.d / "A"], self.d / "x.log", self.script,
                               self.run_with("would convert 0 (new 0)"), self.popen)
        self.assertIn("无需转换", msg)
        self.assertEqual(self.spawned, [])

    def test_errors_are_messages_not_exceptions(self):
        msg = md_convert.start([self.d / "A"], self.d / "x.log", self.script, self.run_with("", 2), self.popen)
        self.assertIn("预检失败", msg)
        msg = md_convert.start([self.d / "A"], self.d / "x.log", self.d / "missing.py", self.run_with(""), self.popen)
        self.assertIn("找不到", msg)
        self.assertEqual(self.spawned, [])

    def test_real_script_path_exists(self):
        self.assertTrue(md_convert.SCRIPT.exists(), md_convert.SCRIPT)


if __name__ == "__main__":
    unittest.main()
