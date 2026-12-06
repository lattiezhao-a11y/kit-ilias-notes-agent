"""Shape checks for the shipped data files (settings.toml, pferd.base.cfg, course table)."""
import configparser
import tomllib
import unittest
from pathlib import Path

from isync import config, paths
from tests.fixtures import CFG_DIR

SKILL = CFG_DIR
CODE = Path(__file__).resolve().parents[1]
PLACEHOLDERS = ["@MIRROR@", "@USERNAME@", "@REDOWNLOAD@", "@TASK_DELAY@", "@TRANSFORM@"]


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.s = tomllib.loads((SKILL / "settings.toml").read_text(encoding="utf-8"))

    def test_sections_and_key_values(self):
        for sec in ["paths", "import", "layout", "classify", "match", "guard", "edition", "pferd"]:
            self.assertIn(sec, self.s)
        self.assertEqual(self.s["schema"], 1)
        self.assertRegex(self.s["active_semester"], r"^(WS|SS)\d{4}$")
        self.assertEqual(self.s["import"]["auto_ext"], [".pdf"])
        self.assertEqual(self.s["pferd"]["redownload"], "always-smart")
        self.assertEqual(self.s["pferd"]["version"], "3.10.1")

    def test_submission_ignored_by_default(self):
        self.assertIn("(^|/)Submission(/|$)", self.s["import"]["ignore_patterns"])

    def test_paths_and_ignore_ext(self):
        for k in ("mirror_dir", "report_dir", "archive_dir", "changes_dir"):
            self.assertIsInstance(self.s["paths"][k], str)
        for k in ("report_dir", "archive_dir", "changes_dir"):  # vault-relative
            self.assertFalse(self.s["paths"][k].startswith(("/", "~")), k)
        self.assertEqual(self.s["import"]["ignore_ext"], [".html", ".url", ".mp4", ".webm", ".mkv", ".m4v"])

    def test_active_semester_has_course_table(self):
        table = SKILL / "courses" / f"{self.s['active_semester']}.toml"
        data = tomllib.loads(table.read_text(encoding="utf-8"))
        self.assertEqual(data["semester"], self.s["active_semester"])
        self.assertEqual(data["schema"], 1)
        config.parse_course_table(data, self.s["active_semester"], table.name)


class PferdTemplateTest(unittest.TestCase):
    def setUp(self):
        self.raw = (CODE / "pferd.base.cfg").read_text(encoding="utf-8")

    def test_placeholders_each_once(self):
        for ph in PLACEHOLDERS:
            self.assertEqual(self.raw.count(ph), 1, ph)

    def test_parses_after_substitution(self):
        text = (self.raw.replace("@MIRROR@", "/tmp/m").replace("@USERNAME@", "u")
                .replace("@REDOWNLOAD@", "always-smart").replace("@TASK_DELAY@", "0.5")
                .replace("@TRANSFORM@", "    (.*) -re-> !"))
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(text)
        self.assertEqual(set(cp.sections()), {"auth:kit", "crawl:discover", "crawl:kit"})
        self.assertEqual(cp.defaults()["working_dir"], "/tmp/m")
        self.assertEqual(cp["auth:kit"]["username"], "u")
        self.assertEqual(cp["crawl:kit"]["redownload"], "always-smart")
        self.assertEqual(cp["crawl:kit"]["task_delay"], "0.5")
        self.assertEqual(cp["crawl:discover"]["skip"], "yes")
        self.assertEqual(cp["crawl:discover"]["redownload"], "never")
        self.assertEqual(set(cp["auth:kit"].keys()) - set(cp.defaults()),
                         {"type", "keyring_name", "username"})
        for sec in ["crawl:discover", "crawl:kit"]:
            rules = cp[sec]["transform"].strip().splitlines()
            self.assertEqual(rules[0].strip(), ". -exact->", sec)
            self.assertEqual(cp[sec]["on_conflict"], "no-delete")
            self.assertEqual(rules[-1].strip(), "(.*) -re-> !", sec)
            for key, val in [("tasks", "1"), ("downloads", "1"), ("links", "ignore"),
                             ("videos", "no"), ("forums", "no"), ("target", "desktop")]:
                self.assertEqual(cp[sec][key], val, (sec, key))


if __name__ == "__main__":
    unittest.main()


class PortableCopies(unittest.TestCase):
    def test_both_copies_identical(self):
        here = Path(__file__).resolve().parents[1]
        a = here / "scripts" / "isync" / "portable.py"
        b = here.parent / "course-consolidate" / "scripts" / "portable.py"
        if not b.exists():
            self.skipTest("course-consolidate not installed next to ilias-sync")
        self.assertEqual(a.read_bytes(), b.read_bytes(), "keep both portable.py copies identical")
