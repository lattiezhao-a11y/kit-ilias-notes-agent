"""weekly.py ready: find this week's report, wait for _md conversion, on timeout or stalled conversion report only READY courses."""
import contextlib
import io
import json
import shutil
import tempfile
import types
import unittest
from pathlib import Path

import weekly


class Ready(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.v)
        self.settings = self.v / "settings.toml"
        self.settings.write_text(f'[paths]\nreport_dir = "R"\nmirror_dir = "{self.v.as_posix()}/m"\narchive_dir = "A"\n', encoding="utf-8")
        for f in ("Kurs", "Zwei"):
            (self.v / "Courses" / f).mkdir(parents=True)
        (self.v / "R").mkdir()
        rep = {"courses": [
            {"local_folder": "Kurs", "key": "kurs", "effective_mode": "apply", "notes_status": {"new": 2, "changed": 1}},
            {"local_folder": "Zwei", "key": "zwei", "effective_mode": "apply", "notes_status": {"new": 0, "changed": 0}},
            {"local_folder": "Aus", "key": "aus", "effective_mode": "dry-run", "downgraded_reason": "bulk_update_guard"}]}
        (self.v / "R/2026-12-06_030000_apply.json").write_text(json.dumps(rep), encoding="utf-8")
        self.args = types.SimpleNamespace(max_age_days=3, wait_hours=1, poll_minutes=5)
        self.clock = 0.0
        self.status = {}

    def run_ready(self, pending, running=lambda: True):
        started = []

        def sleep(s):
            self.clock += s

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = weekly.ready(self.v, self.args, pending=pending,
                                start=lambda roots, log, archive: started.append(roots) or "started",
                                running=running, sleep=sleep, status=lambda v: self.status, now=lambda: self.clock, settings_path=self.settings)
        return code, out.getvalue(), started

    def test_waits_until_converted(self):
        seq = iter([3, 0, 1, 0, 0, 0])
        code, out, started = self.run_ready(lambda roots: next(seq))
        self.assertEqual(code, 0, out)
        self.assertIn("READY Kurs new=2 changed=1 md_pending=0", out)
        self.assertNotIn("READY Aus", out)
        self.assertIn("CONFIRM Aus key=aus", out)
        self.assertEqual(started, [])
        self.assertTrue(out.rstrip().endswith("REPORT R/2026-12-06_030000_apply.json"))

    def test_merges_partial_reports(self):
        part = {"courses": [{"local_folder": "Kurs", "key": "kurs", "effective_mode": "apply", "notes_status": {"new": 0, "changed": 0}}]}
        (self.v / "R/2026-12-06_050000_apply.json").write_text(json.dumps(part), encoding="utf-8")
        code, out, _ = self.run_ready(lambda roots: 0)
        self.assertEqual(code, 0)
        self.assertIn("READY Kurs new=0 changed=0", out)  # the newest report wins
        self.assertIn("READY Zwei", out)                  # courses only in the older report are included too
        self.assertEqual(out.count("REPORT "), 2)

    def test_current_manifest_status_wins(self):
        self.status = {"Kurs": (0, 0)}
        _, out, _ = self.run_ready(lambda roots: 0)
        self.assertIn("READY Kurs new=0 changed=0", out)

    def test_restarts_once_then_reports_pending(self):
        code, out, started = self.run_ready(lambda roots: 2 if roots[0].name == "Kurs" else 0, running=lambda: False)
        self.assertEqual(code, 3)
        self.assertEqual(len(started), 1)
        self.assertIn("PENDING Kurs", out)
        self.assertIn("READY Zwei", out)

    def test_timeout(self):
        code, out, _ = self.run_ready(lambda roots: 1)
        self.assertEqual(code, 3)
        self.assertGreaterEqual(self.clock, 3600)

    def test_no_or_old_report(self):
        rep = next((self.v / "R").glob("*.json"))
        import os
        os.utime(rep, (0, 0))
        code, out, _ = self.run_ready(lambda roots: 0)
        self.assertEqual(code, 2)
        rep.unlink()
        code, out, _ = self.run_ready(lambda roots: 0)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()


class ConverterRunning(unittest.TestCase):
    def test_lock_probe(self):
        import os
        import shutil
        import tempfile
        from unittest import mock
        from isync import portable
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        no_systemctl = mock.patch.object(weekly.shutil, "which", return_value=None)
        with mock.patch.dict(os.environ, {"PDF_TO_MD_RUNNING": str(d)}), no_systemctl:
            self.assertFalse(weekly.converter_running())
            with open(d / "123.lock", "a+") as fh:
                portable.lock(fh)
                self.assertTrue(weekly.converter_running())
                portable.unlock(fh)
            self.assertFalse(weekly.converter_running())
