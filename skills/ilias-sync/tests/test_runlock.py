"""runlock.py: flock mutual exclusion (two processes), release, four outcomes of the keyring precheck."""
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from isync import runlock

if os.name == "nt":  # the fake PFERD and keyring helpers are executable shell/Python scripts with a shebang
    raise unittest.SkipTest("needs POSIX executables as test doubles")

HOLD = ("import fcntl,os,sys,time\nfd=os.open(sys.argv[1],os.O_RDWR|os.O_CREAT,0o600)\n"
        "fcntl.flock(fd,fcntl.LOCK_EX)\nprint('held',flush=True)\ntime.sleep(30)")


def fake_python(d: Path, body: str) -> Path:
    p = d / "python"
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(0o755)
    return p


class Lock(unittest.TestCase):
    def test_second_process_is_refused_until_release(self):
        with tempfile.TemporaryDirectory() as t:
            mirror = Path(t) / "m"
            with runlock.RunLock(mirror) as lk:
                self.assertEqual(stat.S_IMODE(os.stat(lk.path).st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(os.stat(mirror / "state").st_mode), 0o700)
                with self.assertRaises(runlock.LockBusy):
                    runlock.RunLock(mirror)
            runlock.RunLock(mirror).release()

    def test_lock_held_by_other_process(self):
        with tempfile.TemporaryDirectory() as t:
            mirror = Path(t)
            (mirror / "state").mkdir()
            p = subprocess.Popen([sys.executable, "-c", HOLD, str(mirror / "state" / "lock")],
                                 stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(p.stdout.readline().strip(), "held")
                with self.assertRaisesRegex(runlock.LockBusy, "已有"):
                    runlock.RunLock(mirror)
            finally:
                p.kill()
                p.wait()
                p.stdout.close()
            runlock.RunLock(mirror).release()


class KeyringCheck(unittest.TestCase):
    def check(self, body, timeout=5):
        with tempfile.TemporaryDirectory() as t:
            return runlock.keyring_check(fake_python(Path(t), body), "uabcd", timeout)

    def test_present_absent(self):
        self.assertEqual(self.check("printf present"), ("present", ""))
        self.assertEqual(self.check("printf absent"), ("absent", ""))

    def test_timeout_is_locked_and_fast(self):
        start = time.monotonic()
        status, why = self.check("sleep 30", timeout=1)
        self.assertEqual(status, "locked")
        self.assertIn("没有返回", why)
        self.assertLess(time.monotonic() - start, 10)

    def test_timeout_kills_grandchildren_too(self):
        start = time.monotonic()
        self.assertEqual(self.check("sleep 30 & sleep 30; wait", timeout=1)[0], "locked")
        self.assertLess(time.monotonic() - start, 10)

    def test_crash_or_garbage_is_locked(self):
        self.assertEqual(self.check("echo boom >&2; exit 1")[0], "locked")
        self.assertEqual(self.check("printf maybe")[0], "locked")

    def test_release_idempotent(self):
        with tempfile.TemporaryDirectory() as t:
            lk = runlock.RunLock(Path(t))
            lk.release()
            lk.release()

    def test_non_utf8_output_and_empty_stderr(self):
        status, why = self.check("printf '\\377'")
        self.assertEqual(status, "locked")
        self.assertIn("非预期输出", why)

    def test_arguments_passed(self):
        status, _ = self.check('[ "$1" = -I ] && [ "$2" = -c ] && [ "$4" = uabcd ] && printf present')
        self.assertEqual(status, "present")

    def test_check_snippet_with_stub_keyring(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "keyring.py").write_text(
                "import os\ndef get_password(service, user):\n"
                "    assert service == 'PFERD'\n    m = os.environ['STUB']\n"
                "    if m == 'raise': raise RuntimeError('locked')\n    return 'S3cr3t!' if m == 'yes' else None\n")
            run = "import sys; sys.path.insert(0, sys.argv.pop(1)); exec(sys.argv.pop(1))"
            for mode, want in [("yes", "present"), ("no", "absent")]:
                r = subprocess.run([sys.executable, "-c", run, t, runlock.CHECK, "uabcd"], capture_output=True,
                                   text=True, env={**os.environ, "STUB": mode})
                self.assertEqual((r.returncode, r.stdout), (0, want))
                self.assertNotIn("S3cr3t", r.stdout + r.stderr)
            r = subprocess.run([sys.executable, "-c", run, t, runlock.CHECK, "u"], capture_output=True,
                               text=True, env={**os.environ, "STUB": "raise"})
            self.assertNotEqual(r.returncode, 0)

    def test_missing_interpreter(self):
        status, why = runlock.keyring_check(Path("/nonexistent/python"), "u", 1)
        self.assertEqual(status, "locked")
        self.assertIn("无法运行", why)

    def test_venv_python_next_to_pferd(self):
        self.assertEqual(runlock.venv_python(Path("/v/bin/pferd")), Path("/v/bin/python"))


if __name__ == "__main__":
    unittest.main()
