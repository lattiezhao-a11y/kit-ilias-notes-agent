"""ilias_sync.py: subcommand dispatch, exit-code mapping (config error 2, lock busy 4), status output."""
import contextlib
import io
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

from isync import cli_cmds
from isync.runlock import LockBusy
from tests.test_config import COURSE, Base

ENTRY = Path(__file__).resolve().parents[1] / "scripts" / "ilias_sync.py"
spec = importlib.util.spec_from_file_location("ilias_sync_entry", ENTRY)
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


class Cli(Base):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(entry.paths, "script_vault", return_value=self.vault), \
                mock.patch.object(entry.paths, "LOCALCFG", self.tmp / "absent.toml"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_status_lists_courses(self):
        self.table(COURSE)
        (self.vault / "Courses" / "Algo").mkdir(parents=True)
        code, out, _ = self.run_main(["status"])
        self.assertEqual(code, 0)
        self.assertIn("algo：Courses/Algo（存在），dry-run，启用", out)
        self.assertIn("来源 main：Algorithmen I", out)

    def test_status_semester_and_flags(self):
        self.table(COURSE.replace("enabled = true", "enabled = false"), sem="SS2027")
        code, out, _ = self.run_main(["status", "--semester", "SS2027"])
        self.assertEqual(code, 0)
        self.assertIn("学期 SS2027", out)
        self.assertIn("algo：Courses/Algo（不存在），dry-run，停用", out)

    def test_status_empty_table(self):
        self.table("")
        self.assertIn("课程表为空", self.run_main(["status"])[1])

    def test_config_error_exit_2(self):
        self.table(COURSE.replace('mode = "dry-run"\n', ""))
        code, _, err = self.run_main(["status"])
        self.assertEqual(code, 2)
        self.assertIn("配置错误", err)

    def test_lock_busy_exit_4(self):
        self.table(COURSE)
        with mock.patch.object(cli_cmds, "status", side_effect=LockBusy("busy")), \
                mock.patch.dict(entry.COMMANDS, {"status": cli_cmds.status}):
            code, _, err = self.run_main(["status"])
            self.assertEqual((code, err.strip()), (4, "busy"))

    def test_unknown_subcommand_exit_2(self):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
            entry.main(["nope"])
        self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
