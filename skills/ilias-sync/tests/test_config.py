"""config.py / paths.py: course-table validation rule by rule, LOCALCFG, target semester, KEY selection, config root."""
import shutil
import tomllib
import tempfile
import unittest
from pathlib import Path

from isync import config, paths
from isync.config import ConfigError
from tests.fixtures import CFG_DIR

CFG_ROOT = CFG_DIR  # skill directory with settings.toml (see fixtures.CFG_DIR)
COURSE = '''
[[course]]
key = "algo"
aliases = ["Algo"]
local_folder = "Algo"
enabled = true
mode = "dry-run"
  [[course.source]]
  title = "Algorithmen I"
  dir = "main"
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.vault = self.tmp / "vault"
        root = paths.config_root(self.vault)
        (root / "courses").mkdir(parents=True)
        shutil.copy(CFG_ROOT / "settings.toml", root / "settings.toml")
        self.root = root
        self.local = self.tmp / "local.toml"
        self.local.write_text('username = "uabcd"\n', encoding="utf-8")

    def table(self, body, sem="WS2026", header=None):
        head = header if header is not None else f'schema = 1\nsemester = "{sem}"\n'
        (self.root / "courses" / f"{sem}.toml").write_text(head + body, encoding="utf-8")

    def load(self, **kw):
        kw.setdefault("localcfg", self.local)
        return config.load(self.vault, **kw)

    def bad(self, body, needle):
        self.table(body)
        with self.assertRaises(ConfigError) as cm:
            self.load()
        self.assertIn(needle, str(cm.exception))


class TableValidation(Base):
    def test_valid_table(self):
        self.table(COURSE)
        cfg = self.load()
        self.assertEqual(cfg.semester, "WS2026")
        self.assertEqual(cfg.courses[0].sources[0].title, "Algorithmen I")
        self.assertEqual(cfg.username, "uabcd")
        self.assertEqual(cfg.mirror, Path(tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))["paths"]["mirror_dir"]).expanduser())

    def test_missing_required_field(self):
        self.bad(COURSE.replace('mode = "dry-run"\n', ""), "缺少必填字段 mode")

    def test_duplicate_key(self):
        self.bad(COURSE + COURSE.replace("Algorithmen I", "X"), "key 'algo' 重复")

    def test_title_referenced_twice(self):
        self.bad(COURSE + COURSE.replace('"algo"', '"algo2"'), "同时被 algo 与 algo2 引用")

    def test_duplicate_source_dir(self):
        extra = '  [[course.source]]\n  title = "T2"\n  dir = "main"\n'
        self.bad(COURSE + extra, "来源 dir 'main' 重复")

    def test_local_folder_unsafe(self):
        for lf in ["a/b", "..", ".hidden", "a\\\\b"]:
            with self.subTest(lf=lf):
                self.bad(COURSE.replace('"Algo"\n', f'"{lf}"\n', 1), "local_folder")

    def test_bad_key_mode_category_regex(self):
        self.bad(COURSE.replace('key = "algo"', 'key = "Algo X"'), ".key")
        self.bad(COURSE.replace('"dry-run"', '"copy"'), ".mode")
        self.bad(COURSE + '  default_category = "Altklausur"\n', "default_category")
        self.bad(COURSE + "  ignore_patterns = ['(']\n", "无法编译")

    def test_table_shapes(self):
        self.bad('[course]\nkey = "algo"\n', "[[course]] 表数组")
        self.bad(COURSE.split("  [[course.source]]")[0] + 'source = ["Algorithmen I"]\n', "source[0]")

    def test_trailing_newline_in_key_and_dir(self):
        self.bad(COURSE.replace('key = "algo"', 'key = "algo\\n"'), ".key")
        self.bad(COURSE.replace('dir = "main"', 'dir = "main\\n"'), ".dir")

    def test_complete_md_names(self):
        self.table(COURSE.replace("enabled = true", 'enabled = true\ncomplete_md = "Algo..v2_complete.md"'))
        self.assertEqual(self.load().courses[0].complete_md, "Algo..v2_complete.md")
        for bad in ["sub/x_complete.md", ".x_complete.md", "x_complete.txt"]:
            with self.subTest(bad=bad):
                self.bad(COURSE.replace("enabled = true", f'enabled = true\ncomplete_md = "{bad}"'),
                         "complete_md")

    def test_title_with_newline_rejected(self):
        self.bad(COURSE.replace('"Algorithmen I"', '"A\\nB"'), "单行")

    def test_no_source(self):
        self.bad(COURSE.split("  [[course.source]]")[0] + "source = []\n", "至少需要一个")

    def test_dirs_rules(self):
        ok = COURSE.replace("enabled = true", 'enabled = true\ndirs = { Vorlesung = "vorlesung", '
                            'extra = { tutor = "Uebung" } }')
        self.table(ok)
        self.assertEqual(self.load().courses[0].dirs["Vorlesung"], "vorlesung")
        for bad, needle in [('dirs = { Skript = "x" }', "未知键"), ('dirs = { Vorlesung = "../x" }', ".."),
                            ('dirs = { Vorlesung = "/abs" }', "相对路径"),
                            ('dirs = { Uebung = "old..data" }', ".."),
                            ('dirs = { extra = { tutor = "Tutor" } }', "extra")]:
            with self.subTest(bad=bad):
                self.bad(COURSE.replace("enabled = true", "enabled = true\n" + bad), needle)

    def test_note_language(self):
        self.table(COURSE.replace("enabled = true", 'enabled = true\nnote_language = " Deutsch "'))
        self.assertEqual(self.load().courses[0].note_language, "Deutsch")
        self.table(COURSE)
        self.assertIsNone(self.load().courses[0].note_language)
        for bad in ('note_language = ""', 'note_language = "course"', 'note_language = 1', 'note_language = "a\\nb"'):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                self.table(COURSE.replace("enabled = true", "enabled = true\n" + bad))
                self.load()

    def test_link_style(self):
        self.assertEqual(config.link_style({}), "markdown")
        self.assertEqual(config.link_style({"link_style": "obsidian"}), "obsidian")
        with self.assertRaises(ConfigError):
            config.link_style({"link_style": "wiki"})

    def test_semester_mismatch_in_file(self):
        self.table(COURSE, header='schema = 1\nsemester = "SS2026"\n')
        with self.assertRaisesRegex(ConfigError, "与目标学期 WS2026 不一致"):
            self.load()


class SemesterAndLocal(Base):
    def test_explicit_semester(self):
        self.table(COURSE, sem="SS2027")
        self.assertEqual(self.load(semester="SS2027").semester, "SS2027")
        self.table(COURSE, sem="WS2026", header='schema = 1\nsemester = "SS2027"\n')
        with self.assertRaises(ConfigError):
            self.load()

    def test_empty_or_bad_semester_arg(self):
        self.table(COURSE)
        for sem in ["", "WS2026\n", "ws2026"]:
            with self.subTest(sem=sem), self.assertRaisesRegex(ConfigError, "--semester"):
                self.load(semester=sem)

    def test_settings_missing_field(self):
        self.table(COURSE)
        st = self.root / "settings.toml"
        st.write_text(st.read_text(encoding="utf-8").replace("ignore_patterns = ", "# ignore_patterns = ", 1),
                      encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, r"\[import\]\.ignore_patterns"):
            self.load()

    def test_semester_table_missing(self):
        self.table(COURSE)
        with self.assertRaisesRegex(ConfigError, "课程表 不存在"):
            self.load(semester="SS2030")

    def test_missing_localcfg(self):
        self.table(COURSE)
        self.local.unlink()
        with self.assertRaisesRegex(ConfigError, "username"):
            self.load()
        self.assertIsNone(self.load(require_local=False).username)

    def test_localcfg_overrides_and_bad_username(self):
        self.table(COURSE)
        self.local.write_text('username = "u1"\nmirror_dir = "/x/m"\npferd_bin = "/x/p"\n', encoding="utf-8")
        cfg = self.load()
        self.assertEqual((cfg.mirror, cfg.pferd_bin), (Path("/x/m"), Path("/x/p")))
        self.local.write_text('username = "a b"\n', encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, "username"):
            self.load()


class Selection(Base):
    def setUp(self):
        super().setUp()
        off = COURSE.replace('"algo"', '"bs"').replace("Algorithmen I", "BS").replace("true", "false")
        self.table(COURSE + off)
        self.cfg = self.load()

    def test_default_is_enabled(self):
        self.assertEqual([c.key for c in config.select(self.cfg, [])], ["algo"])

    def test_unknown_and_disabled_and_dedupe(self):
        with self.assertRaisesRegex(ConfigError, "可用：algo, bs"):
            config.select(self.cfg, ["nope"])
        with self.assertRaisesRegex(ConfigError, "bs 已停用"):
            config.select(self.cfg, ["bs"])
        self.assertEqual(len(config.select(self.cfg, ["algo", "algo"])), 1)

    def test_no_enabled(self):
        self.table("")
        with self.assertRaisesRegex(ConfigError, "没有启用的课程"):
            config.select(self.load(), [])


class ConfigRoot(unittest.TestCase):
    def test_agents_copy_reads_claude_root(self):
        with tempfile.TemporaryDirectory() as t:
            v = Path(t)
            start = v / ".agents" / "skills" / "ilias-sync" / "scripts" / "isync"
            start.mkdir(parents=True)
            self.assertEqual(paths.find_vault(start), v)
            self.assertEqual(paths.config_root(v), v / ".claude" / "skills" / "ilias-sync")

    def test_real_layout(self):
        self.assertTrue((CFG_ROOT / "settings.toml").is_file())
        self.assertIn(CFG_ROOT.parts[-3:], [(".claude", "skills", "ilias-sync"), (".agents", "skills", "ilias-sync")]
                      + [(p, "skills", "ilias-sync") for p in CFG_ROOT.parts[-3:-2]])  # vault install or source repo


if __name__ == "__main__":
    unittest.main()
