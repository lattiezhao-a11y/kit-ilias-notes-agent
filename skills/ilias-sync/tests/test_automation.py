"""Weekly automation on all systems: catch-up logic of weekly_run.py and the files install.py would install."""
import datetime
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AUTO = Path(__file__).resolve().parents[1] / "automation"


def load(name):
    spec = importlib.util.spec_from_file_location(name, AUTO / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


wr = load("weekly_run")
inst = load("install")
ra = load("run_agent")
D = datetime.datetime


class Due(unittest.TestCase):
    def test_last_due(self):
        self.assertEqual(wr.last_due(D(2026, 12, 6, 3, 0)), D(2026, 12, 6, 3, 0))      # Sunday 03:00
        self.assertEqual(wr.last_due(D(2026, 12, 6, 2, 59)), D(2026, 11, 29, 3, 0))    # just before
        self.assertEqual(wr.last_due(D(2026, 12, 9, 12, 0)), D(2026, 12, 6, 3, 0))     # Wednesday


class WeeklyRun(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        p = mock.patch.object(wr, "STATE", self.d / "state")
        p.start()
        self.addCleanup(p.stop)
        self.calls = []

    def fake(self, codes):
        def run(cmd, **kw):
            self.calls.append(Path(cmd[1]).name)
            return subprocess.CompletedProcess(cmd, codes.pop(0))
        return run

    def test_failed_sync_is_retried_and_skips_stage_2(self):
        vault = str(self.d)
        self.assertEqual(wr.main([vault, "--agent", "claude"], run=self.fake([1]), now=D(2026, 12, 6, 3, 1)), 1)
        self.assertEqual(self.calls, ["ilias_sync.py"])
        self.assertEqual(wr.main([vault, "--agent", "claude"], run=self.fake([3, 0]), now=D(2026, 12, 7, 9, 0)), 0)
        self.assertEqual(self.calls, ["ilias_sync.py", "ilias_sync.py", "run_agent.py"])
        # later logins in the same week do nothing; the next Sunday runs again
        self.assertEqual(wr.main([vault], run=self.fake([]), now=D(2026, 12, 9, 8, 0)), 0)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(wr.main([vault], run=self.fake([0]), now=D(2026, 12, 13, 3, 5)), 0)
        self.assertEqual(len(self.calls), 4)


class Installers(unittest.TestCase):
    def test_systemd(self):
        units = inst.systemd_units(Path("/v"), "codex", "/usr/bin/python3")
        self.assertIn("OnSuccess=ilias-weekly-integrate.service", units["ilias-weekly-sync.service"])
        self.assertIn("run_agent.py", units["ilias-weekly-integrate.service"])
        self.assertNotIn("@", "".join(units.values()))
        self.assertNotIn("ilias-weekly-integrate.service", inst.systemd_units(Path("/v"), None, "py"))

    def test_launchd(self):
        text = inst.launchd_plist(Path("/Users/me/vault & notes"), "claude", "/usr/bin/python3")
        self.assertIn("<key>Weekday</key><integer>0</integer>", text)
        self.assertIn("<key>RunAtLoad</key><true/>", text)
        self.assertIn("vault &amp; notes", text)
        self.assertIn("<string>--agent</string>", text)

    def test_windows_task(self):
        text = inst.task_xml(Path("C:/Users/me/vault"), None, "C:/Python/python.exe")
        for part in ("<Sunday/>", "<LogonTrigger>", "<StartWhenAvailable>true</StartWhenAvailable>",
                     "weekly_run.py", "--log"):
            self.assertIn(part, text)
        self.assertNotIn("--agent", text)


class RunAgent(unittest.TestCase):
    def test_commands(self):
        with mock.patch.object(ra.shutil, "which", side_effect=lambda n: f"/bin/{n}"):
            self.assertEqual(ra.command("claude", "P", Path("/v"))[:3], ["/bin/claude", "-p", "P"])
            self.assertIn("workspace-write", ra.command("codex", "P", Path("/v")))
        with mock.patch.object(ra.shutil, "which", return_value=None), self.assertRaises(FileNotFoundError):
            ra.command("claude", "P", Path("/v"))


if __name__ == "__main__":
    unittest.main()
