"""doctor: pass/fail of each check and the exit code."""
import argparse
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isync import doctor, paths
from tests.test_config import COURSE, Base
from tests.test_runner import FAKE
from tests.fs import CASE_SENSITIVE

if os.name == "nt":  # the fake PFERD and keyring helpers are executable shell/Python scripts with a shebang
    raise unittest.SkipTest("needs POSIX executables as test doubles")

class Doctor(Base):
    def setUp(self):
        super().setUp()
        self.table(COURSE)
        (self.vault / "Courses" / "Algo").mkdir(parents=True)
        self.mirror = self.tmp / "mirror"
        self.write_local()

    def write_local(self, mirror=None, pferd=None):
        self.local.write_text(f'username = "uabcd"\nmirror_dir = "{mirror or self.mirror}"\n'
                              f'pferd_bin = "{pferd or FAKE / "pferd"}"\n', encoding="utf-8")

    def run_doctor(self, **env):
        out = io.StringIO()
        with mock.patch.object(paths, "LOCALCFG", self.local), mock.patch.dict(os.environ, env), \
                contextlib.redirect_stdout(out):
            code = doctor.doctor(self.vault, argparse.Namespace(semester=None))
        return code, out.getvalue()

    def test_all_green(self):
        code, out = self.run_doctor()
        self.assertEqual(code, 0, out)
        self.assertIn("全部通过", out)
        self.assertIn("keyring.backends.SecretService.Keyring", out)

    def test_each_failure_is_reported(self):
        for env, needle in [({"FAKE_KEYRING": "absent"}, "❌ keyring 密码"),
                            ({"FAKE_PFERD_VERSION": "3.9.0"}, "❌ PFERD"),
                            ({"FAKE_PFERD_VERSION": "13.10.1"}, "❌ PFERD"),
                            ({"FAKE_PYPDF": "missing"}, "❌ pypdf"), ({"FAKE_PYPDF": "6.0.0"}, "❌ pypdf"),
                            ({"FAKE_KEYRING": "maybe"}, "❌ keyring 密码"),
                            ({"FAKE_BACKEND": "keyring.backends.fail.Keyring"}, "❌ keyring 后端"),
                            ({"FAKE_BACKEND": "keyring.backends.null.Keyring"}, "❌ keyring 后端")]:
            with self.subTest(env=env):
                code, out = self.run_doctor(**env)
                self.assertEqual(code, 2)
                self.assertIn(needle, out)
                self.assertIn("修复：", out)

    def test_source_manifest_missing(self):
        with mock.patch.object(doctor, "MANIFEST_SCRIPT", self.tmp / "missing" / "source_manifest.py"):
            code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ source_manifest.py", out)

    @unittest.skipUnless(CASE_SENSITIVE, "file system ignores case")
    def test_layout_twin_dirs(self):
        (self.vault / "Courses" / "Algo" / "Vorlesung").mkdir()
        (self.vault / "Courses" / "Algo" / "vorlesung").mkdir()
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 布局 algo", out)

    def test_missing_extra_is_warning(self):
        self.table(COURSE.replace("enabled = true", 'enabled = true\ndirs = { extra = { nope = "Uebung" } }'))
        code, out = self.run_doctor()
        self.assertEqual(code, 0, out)
        self.assertIn("⚠️ 布局 algo extra", out)

    def test_bad_layout_settings_in_config_item(self):
        st = self.root / "settings.toml"
        st.write_text(st.read_text(encoding="utf-8").replace('Uebung     = "Uebung/Original"', 'Uebung = "../x"'),
                      encoding="utf-8")
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 配置", out)
        self.assertNotIn("✅ 配置", out)

    def test_missing_course_dir(self):
        (self.vault / "Courses" / "Algo").rmdir()
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 课程目录 algo", out)

    def test_missing_localcfg_does_not_crash(self):
        self.local.unlink()
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 本机配置", out)
        self.assertNotIn("keyring 密码", out)

    def test_mirror_inside_vault(self):
        self.write_local(self.vault / "m")
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 镜像路径", out)

    def test_mirror_permissions(self):
        (self.mirror / "pferd").mkdir(parents=True)
        os.chmod(self.mirror, 0o700)
        (self.mirror / "pferd").chmod(0o700)
        cookies = self.mirror / "pferd" / ".cookies"
        cookies.write_text("c")
        cookies.chmod(0o644)
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn(".cookies", out)

    def test_pdftotext_missing_is_warning_only(self):
        with mock.patch.object(doctor.portable, "pdf_backend", return_value=None):
            code, out = self.run_doctor()
        self.assertEqual(code, 0)
        self.assertIn("⚠️ PDF 文字提取", out)

    def test_bad_table_reports_and_stops(self):
        self.table(COURSE.replace('mode = "dry-run"\n', ""))
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 配置", out)

    def test_bad_pferd_settings_reported_not_raised(self):
        st = self.root / "settings.toml"
        st.write_text(st.read_text(encoding="utf-8").replace('version       = "3.10.1"', ""), encoding="utf-8")
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ 配置", out)
        self.assertNotIn("✅ 配置", out)
        self.assertIn("local.toml", out)

    def test_pferd_missing(self):
        self.write_local(pferd=self.tmp / "nope" / "pferd")
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn("❌ PFERD", out)

    def test_dir_and_report_modes(self):
        d = self.mirror / "discover"
        d.mkdir(parents=True)
        os.chmod(self.mirror, 0o700)
        d.chmod(0o755)
        (d / ".report").write_text("{}")
        (d / ".report").chmod(0o644)
        code, out = self.run_doctor()
        self.assertEqual(code, 2)
        self.assertIn(str(d), out)
        self.assertIn(".report", out)

    def test_mirror_is_a_file_or_symlinked_subdir(self):
        self.mirror.write_text("x")
        self.assertIn("不是目录", self.run_doctor()[1])
        self.mirror.unlink()
        self.mirror.mkdir(mode=0o700)
        other = self.tmp / "other"
        other.mkdir(mode=0o755)
        (self.mirror / "pferd").symlink_to(other)
        code, out = self.run_doctor()
        self.assertIn("✅ 镜像权限", out)
        self.assertIn("符号链接", out)

    def test_cli_dispatch_with_semester(self):
        from tests.test_cli import entry
        self.table(COURSE, sem="SS2027")
        out = io.StringIO()
        with mock.patch.object(entry.paths, "script_vault", return_value=self.vault), \
                mock.patch.object(paths, "LOCALCFG", self.local), contextlib.redirect_stdout(out):
            code = entry.main(["doctor", "--semester", "SS2027"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("SS2027", out.getvalue())

class MirrorProblems(unittest.TestCase):
    def test_sibling_and_nesting(self):

        with tempfile.TemporaryDirectory() as t:
            v = Path(t) / "base"
            v.mkdir()
            self.assertEqual(paths.mirror_problems(v, Path(t) / "base-mirror"), [])
            self.assertTrue(paths.mirror_problems(v, v / "m"))
            self.assertTrue(paths.mirror_problems(v / "Courses", v))
            link = Path(t) / "link"
            link.symlink_to(v)
            self.assertTrue(paths.mirror_problems(v, link / "m"))
            m = Path(t) / "m"
            (m).mkdir()
            (m / "state").symlink_to(v)
            self.assertIn("符号链接", paths.mirror_problems(v, m)[0])

if __name__ == "__main__":
    unittest.main()
