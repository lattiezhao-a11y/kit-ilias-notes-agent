"""runner.py: uses fake_pferd to cover ok / non-zero exit / hang after printing Password / TFA / silent hang / report not updated / keyring missing or stuck."""
import json
import os
import shutil
import stat
import tempfile
import time
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from isync import runner
from isync.config import Config, ConfigError
from tests.test_config import CFG_ROOT

if os.name == "nt":  # the fake PFERD and keyring helpers are executable shell/Python scripts with a shebang
    raise unittest.SkipTest("needs POSIX executables as test doubles")

FAKE = Path(__file__).resolve().parent / "fake_pferd"


def make_cfg(mirror: Path, **pferd) -> Config:
    s = tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))
    s["pferd"].update(pferd)
    return Config(Path("/v"), CFG_ROOT, s, "WS2026", [], "uabcd", mirror, FAKE / "pferd")


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.mirror = self.tmp / "mirror"
        self.cfgfile = self.tmp / "pferd.cfg"
        self.cfgfile.write_text("x")

    def run_mode(self, mode, section="kit", keyring="present", **pferd):
        env = {"FAKE_PFERD_MODE": mode, "FAKE_KEYRING": keyring, "FAKE_PFERD_PIDFILE": str(self.tmp / "kid.pid")}
        with mock.patch.dict(os.environ, env):
            start = time.monotonic()
            r = runner.run_pferd(make_cfg(self.mirror, **pferd), section, self.cfgfile, "run1")
            return r, time.monotonic() - start

    def test_ok_and_permissions(self):
        r, _ = self.run_mode("ok")
        self.assertEqual((r.kind, r.exit_code), ("ok", 0))
        sess = json.loads((self.mirror / "pferd" / ".session").read_text(encoding="utf-8"))
        self.assertTrue(sess["sid_is_pid"])
        self.assertEqual(sess["argv"], ["--config", str(self.cfgfile), "-C", "kit"])
        self.assertEqual(sess["no_update"], "1")
        for p in [self.mirror / "pferd" / ".report", self.mirror / "pferd" / ".cookies", r.log,
                  self.mirror / "pferd" / ".session"]:
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600, p)
        for d in [self.mirror, self.mirror / "pferd", self.mirror / "state"]:
            self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700, d)
        self.assertIn(b"Loading config", r.log.read_bytes())

    def test_discover_section_reads_discover_report(self):
        self.assertEqual(self.run_mode("ok", section="discover")[0].kind, "ok")
        self.assertTrue((self.mirror / "discover" / ".report").exists())

    def test_prompt_split_across_chunks(self):
        r, took = self.run_mode("split", kill_grace_s=1)
        self.assertEqual(r.kind, "auth_prompt")
        self.assertLess(took, 10)

    def test_stdout_closed_but_still_running_times_out(self):
        r, took = self.run_mode("closeout", section="discover", discover_timeout_s=10, kill_grace_s=1)
        self.assertEqual(r.kind, "timeout")
        self.assertLess(took, 20)

    def assert_dead(self, pid):
        for _ in range(100):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        self.fail(f"进程 {pid} 仍在运行")

    def test_grandchild_killed_after_leader_exits(self):
        r, _ = self.run_mode("grandchild", kill_grace_s=1)
        self.assertEqual(r.kind, "auth_prompt")
        self.assert_dead(int((self.tmp / "kid.pid").read_text(encoding="utf-8")))

    def test_sigterm_ignored_escalates_to_sigkill(self):
        r, took = self.run_mode("termignore", kill_grace_s=1)
        self.assertEqual(r.kind, "auth_prompt")
        self.assert_dead(int((self.tmp / "kid.pid").read_text(encoding="utf-8")))
        self.assertLess(took, 10)

    def test_exit_nonzero(self):
        self.assertEqual(self.run_mode("fail")[0].kind, "exit_nonzero")

    def test_password_prompt_killed_fast(self):
        r, took = self.run_mode("prompt", kill_grace_s=1)
        self.assertEqual(r.kind, "auth_prompt")
        self.assertLess(took, 10)

    def test_tfa_prompt(self):
        r, took = self.run_mode("tfa", kill_grace_s=1)
        self.assertEqual(r.kind, "tfa_prompt")
        self.assertIn("2FA", r.detail)
        self.assertLess(took, 10)

    def test_silent_hang_hits_deadline(self):
        r, took = self.run_mode("silent", section="discover", discover_timeout_s=10, kill_grace_s=1)
        self.assertEqual(r.kind, "timeout")
        self.assertGreaterEqual(took, 9)
        self.assertLess(took, 20)

    def test_report_not_updated(self):
        old = self.mirror / "pferd" / ".report"
        old.parent.mkdir(parents=True)
        old.write_text("{}")
        os.utime(old, (1, 1))
        self.assertEqual(self.run_mode("stale")[0].kind, "report_stale")

    def test_keyring_absent_does_not_start_pferd(self):
        r, took = self.run_mode("ok", keyring="absent")
        self.assertEqual((r.kind, r.log), ("auth_missing", None))
        self.assertFalse((self.mirror / "pferd").exists())
        self.assertLess(took, 30)

    def test_keyring_hang_is_locked(self):
        r, took = self.run_mode("ok", keyring="hang", keyring_check_timeout_s=1)
        self.assertEqual(r.kind, "keyring_locked")
        self.assertLess(took, 10)


class TimingSettings(unittest.TestCase):
    def test_hostile_values(self):
        hostile = [float("nan"), float("inf"), float("-inf"), -1, True, "", "5", None]
        for key in ["timeout_min", "discover_timeout_s", "keyring_check_timeout_s", "kill_grace_s"]:
            for v in hostile:
                with self.subTest(key=key, v=v), self.assertRaisesRegex(ConfigError, key):
                    runner.timing(make_cfg(Path("/m"), **{key: v}))
        for v in [[], [""], ["  "], "Password:", [1], None]:
            with self.subTest(prompt=v), self.assertRaisesRegex(ConfigError, "prompt_patterns"):
                runner.timing(make_cfg(Path("/m"), prompt_patterns=v))

    def test_missing_keys_and_section(self):
        for key in ["timeout_min", "discover_timeout_s", "keyring_check_timeout_s", "kill_grace_s",
                    "prompt_patterns"]:
            c = make_cfg(Path("/m"))
            del c.settings["pferd"][key]
            with self.subTest(key=key), self.assertRaisesRegex(ConfigError, key):
                runner.timing(c)
        for bad in [None, "x"]:
            c = make_cfg(Path("/m"))
            if bad is None:
                del c.settings["pferd"]
            else:
                c.settings["pferd"] = bad
            with self.subTest(pferd=bad), self.assertRaisesRegex(ConfigError, r"\[pferd\]"):
                runner.timing(c)

    def test_defaults_valid(self):
        t = runner.timing(make_cfg(Path("/m")))
        self.assertEqual((t["timeout_min"], t["kill_grace_s"]), (30, 5))


if __name__ == "__main__":
    unittest.main()
