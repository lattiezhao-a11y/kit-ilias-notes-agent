"""discover / login: title output and JSON, same-name warning, failure exit code, lock busy, mirror inside vault, non-TTY login."""
import contextlib
import io
import json
import os
import time
import unittest
from unittest import mock

from isync import cli_pferd, paths
from isync.config import ConfigError
from isync.runlock import RunLock
from tests.test_cli import entry
from tests.test_config import COURSE, Base
from tests.test_runner import FAKE

if os.name == "nt":  # the fake PFERD and keyring helpers are executable shell/Python scripts with a shebang
    raise unittest.SkipTest("needs POSIX executables as test doubles")

FOUND = {"found": [".", "Algorithmen I", "Algorithmen I/x.pdf", "Algo", "Algo_1", "Description.html"],
         "known": [], "encountered_warnings": [], "encountered_errors": []}


class Session(Base):
    def setUp(self):
        super().setUp()
        self.table(COURSE)
        self.mirror = self.tmp / "mirror"
        self.local.write_text(f'username = "uabcd"\nmirror_dir = "{self.mirror}"\npferd_bin = "{FAKE / "pferd"}"\n',
                              encoding="utf-8")
        self.env = {"FAKE_PFERD_MODE": "ok", "FAKE_KEYRING": "present", "FAKE_PFERD_REPORT": json.dumps(FOUND)}

    def call(self, argv, **env):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(entry.paths, "script_vault", return_value=self.vault), \
                mock.patch.object(paths, "LOCALCFG", self.local), mock.patch.dict(os.environ, {**self.env, **env}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(argv)
        return code, out.getvalue(), err.getvalue()


class Discover(Session):
    def test_text_output(self):
        code, out, _ = self.call(["discover"])
        self.assertEqual(code, 0)
        self.assertIn("- Algorithmen I", out)
        self.assertNotIn("Description.html", out)
        self.assertIn("「Algo」与「Algo_1」", out)
        cfg = (self.mirror / "state" / "pferd.generated.cfg").read_text(encoding="utf-8")
        self.assertIn('"Algorithmen I" --> WS2026/algo/main', cfg)

    def test_json_output(self):
        code, out, _ = self.call(["discover", "--json"])
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["titles"], ["Algo", "Algo_1", "Algorithmen I"])
        self.assertEqual(len(data["warnings"]), 1)
        self.assertEqual(data["editions"], {"Algo": None, "Algo_1": None, "Algorithmen I": None})

    def test_fetch_failure_exit_1(self):
        code, _, err = self.call(["discover"], FAKE_KEYRING="absent")
        self.assertEqual(code, 1)
        self.assertIn("auth_missing", err)

    def test_lock_busy_exit_4_and_config_untouched(self):
        self.mirror.mkdir()
        old = self.mirror / "state" / "pferd.generated.cfg"
        with RunLock(self.mirror):
            old.write_text("OLD")
            for cmd in (["discover"], ["login"]):
                with mock.patch.object(cli_pferd.sys.stdin, "isatty", return_value=True):
                    code, _, err = self.call(cmd)
                self.assertEqual(code, 4, cmd)
        self.assertEqual(old.read_text(encoding="utf-8"), "OLD")

    def test_pferd_missing_exit_2_without_side_effects(self):
        self.local.write_text(f'username = "u"\nmirror_dir = "{self.mirror}"\npferd_bin = "{self.tmp / "nope"}"\n',
                              encoding="utf-8")
        code, _, err = self.call(["discover"])
        self.assertEqual(code, 2)
        self.assertIn("pip install", err)
        self.assertFalse(self.mirror.exists())

    def test_bad_settings_leave_no_mirror(self):
        st = self.root / "settings.toml"
        st.write_text(st.read_text(encoding="utf-8").replace('"always-smart"', '"sometimes"'), encoding="utf-8")
        self.assertEqual(self.call(["discover"])[0], 2)
        self.assertFalse(self.mirror.exists())

    def test_mirror_is_file_exit_2(self):
        self.mirror.write_text("x")
        self.assertEqual(self.call(["discover"])[0], 2)

    def test_mirror_inside_vault_exit_2(self):
        self.local.write_text(f'username = "u"\nmirror_dir = "{self.vault / "m"}"\npferd_bin = "{FAKE / "pferd"}"\n',
                              encoding="utf-8")
        code, _, err = self.call(["discover"])
        self.assertEqual(code, 2)
        self.assertFalse((self.vault / "m").exists())

    def test_corrupt_report_exit_1(self):
        code, _, err = self.call(["discover"], FAKE_PFERD_REPORT='["x"]')
        self.assertEqual(code, 1)
        self.assertIn("抓取失败", err)


class Login(Session):
    def test_non_tty_fails_immediately(self):
        with mock.patch.object(cli_pferd.sys.stdin, "isatty", return_value=False):
            code, _, err = self.call(["login"])
        self.assertEqual(code, 2)
        self.assertIn("终端", err)
        self.assertFalse(self.mirror.exists())

    def test_tty_then_noninteractive_check(self):
        with mock.patch.object(cli_pferd.sys.stdin, "isatty", return_value=True), \
                mock.patch.object(cli_pferd.subprocess, "Popen", wraps=cli_pferd.subprocess.Popen) as popen:
            code, out, _ = self.call(["login"])
        self.assertEqual(code, 0)
        self.assertIn("登录成功", out)
        self.assertNotIn("start_new_session", popen.call_args_list[0].kwargs)

    def test_interactive_timeout(self):
        with mock.patch.object(cli_pferd.sys.stdin, "isatty", return_value=True), \
                mock.patch.object(cli_pferd, "LOGIN_TIMEOUT_S", 1):
            start = time.monotonic()
            code, _, err = self.call(["login"], FAKE_PFERD_MODE="silent")
            self.assertLess(time.monotonic() - start, 15)
        self.assertEqual(code, 1)
        self.assertIn("未完成", err)

    def tty(self):
        return mock.patch.object(cli_pferd.sys.stdin, "isatty", return_value=True)

    def test_permissions_tightened_even_when_login_fails(self):
        d = self.mirror / "discover"
        d.mkdir(parents=True)
        (d / ".cookies").write_text("c")
        (d / ".cookies").chmod(0o644)
        with self.tty():
            self.assertEqual(self.call(["login"], FAKE_PFERD_MODE="fail")[0], 1)
        self.assertEqual(os.stat(d / ".cookies").st_mode & 0o777, 0o600)

    def test_dangling_symlink_mirror_exit_2(self):
        self.mirror.symlink_to(self.tmp / "gone")
        self.assertEqual(self.call(["discover"])[0], 2)

    def test_interactive_nonzero_and_recheck_failure(self):
        with self.tty():
            code, _, err = self.call(["login"], FAKE_PFERD_MODE="fail")
        self.assertEqual(code, 1)
        self.assertIn("退出码 1", err)
        with self.tty():
            code, _, err = self.call(["login"], FAKE_KEYRING="absent")
        self.assertEqual(code, 1)
        self.assertIn("auth_missing", err)

    def test_ctrl_c_is_clean(self):
        real = cli_pferd.subprocess.Popen

        def popen(*a, **kw):
            proc = real(*a, **kw)
            proc.wait = mock.Mock(side_effect=[KeyboardInterrupt, 0, 0])
            proc.poll = mock.Mock(return_value=None)
            return proc

        with self.tty(), mock.patch.object(cli_pferd.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(cli_pferd, "stop") as stop:
            code, _, err = self.call(["login"], FAKE_PFERD_MODE="silent")
        self.assertEqual(code, 1)
        self.assertIn("Ctrl-C", err)
        stop.assert_called_once()
        real_proc = stop.call_args.args[0]
        os.kill(real_proc.pid, 9)
        os.waitpid(real_proc.pid, 0)
        real_proc.returncode = -9

    def test_open_session_requires_username(self):
        self.local.write_text(f'mirror_dir = "{self.mirror}"\n', encoding="utf-8")
        with mock.patch.object(paths, "LOCALCFG", self.local), self.assertRaises(ConfigError):
            cli_pferd.open_session(self.vault, None)


if __name__ == "__main__":
    unittest.main()
