"""Pure logic of the add command: short title, course-name matching, newest of several editions, ambiguity, local folder matching and creation, course-table append and rollback."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isync import cli_add, ilias_web, paths
from isync.config import ConfigError
from tests.fixtures import ALGO_TABLE
from tests.test_config import CFG_ROOT

MEMBERS = [("24500 – Algorithmen I", 2638258), ("24516 – Datenbanksysteme", 2652381),
           ("24500 – Algorithmen I", 2913712), ("2424009 – Betriebssysteme WS 25/26", 2760297),
           ("2424009 – Betriebssysteme WS 26/27", 3028395), ("2424005 – Theoretische Grundlagen der Informatik", 2733272)]
PAGES = {2638258: "Algorithmen I SS 2025", 2913712: "Algorithmen I SS 2026"}


class Pick(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(ilias_web, "course_page", side_effect=lambda r, c: PAGES.get(r, ""))
        p.start()
        self.addCleanup(p.stop)

    def test_short_title(self):
        self.assertEqual(cli_add.short_title("2424009 – Betriebssysteme WS 26/27"), "Betriebssysteme")
        self.assertEqual(cli_add.short_title("24500 – Algorithmen I"), "Algorithmen I")

    def test_latest_edition(self):
        self.assertEqual(cli_add.pick("Algorithmen", MEMBERS, "c")[1], 2913712)
        self.assertEqual(cli_add.pick("Betriebssysteme", MEMBERS, "c")[1:], (3028395, "WS2026"))

    def test_not_member_and_ambiguous(self):
        with self.assertRaisesRegex(ConfigError, "先加入"):
            cli_add.pick("Quantencomputing", MEMBERS, "c")
        with self.assertRaisesRegex(ConfigError, "多门不同的课"):
            cli_add.pick("s", [("A – Datenbanksysteme", 1), ("B – Betriebssysteme", 2)], "c")


class Local(unittest.TestCase):
    def setUp(self):
        self.vault = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.vault)
        for n in ("Algo", "Betriebsystem", "Tgi"):
            (self.vault / "Courses" / n).mkdir(parents=True)

    def test_folder_matching(self):
        self.assertEqual(cli_add.local_folder(self.vault, "Algo", "24500 – Algorithmen I"), ("Algo", False))
        self.assertEqual(cli_add.local_folder(self.vault, "Betriebssysteme", "2424009 – Betriebssysteme WS 26/27"),
                         ("Betriebsystem", False))
        self.assertEqual(cli_add.local_folder(self.vault, "Datenbanken", "24516 – Datenbanksysteme"),
                         ("Datenbanksysteme", True))

    def test_folder_priority_and_abbreviations(self):
        for n in ["Algo", "Machine learning", "Tgi", "Robotik", "Digital technic"]:
            (self.vault / "Courses" / n).mkdir(parents=True, exist_ok=True)
        f = cli_add.local_folder
        self.assertEqual(f(self.vault, "Machine Learning", "2400018 – Machine Learning – Foundations and Algorithms"),
                         ("Machine learning", False))
        self.assertEqual(f(self.vault, "Theoretische Grundlagen der Informatik",
                           "2424005 – Theoretische Grundlagen der Informatik"), ("Tgi", False))
        self.assertEqual(f(self.vault, "Robotics I", "2424152 – Robotics I - Introduction to Robotics"), ("Robotik", False))
        self.assertEqual(f(self.vault, "Algo", "24500 – Algorithmen I"), ("Algo", False))

    def test_short_title_dash_semester(self):
        self.assertEqual(cli_add.short_title("2400158 – Grundlagen der künstlichen Intelligenz - WS26-27"),
                         "Grundlagen der künstlichen Intelligenz")

    def test_same_title_pferd_names(self):
        self.assertTrue(cli_add.same_title("2424009 – Betriebssysteme WS 26/27", "2424009 – Betriebssysteme WS 26-27"))
        self.assertTrue(cli_add.same_title("Numerische Mathematik für X (SS26)", "Numerische Mathematik  für X (SS26)"))
        self.assertFalse(cli_add.same_title("Analysis 2", "Analysis I"))

    def test_append_and_rollback(self):
        root = paths.config_root(self.vault)
        (root / "courses").mkdir(parents=True)
        shutil.copy(CFG_ROOT / "settings.toml", root / "settings.toml")
        table = root / "courses" / "WS2026.toml"
        table.write_text(ALGO_TABLE, encoding="utf-8")
        cli_add.append_course(root, "WS2026", "dbs", ["Datenbanken"], "Datenbanksysteme", "24516 – Datenbanksysteme")
        self.assertIn('title = "24516 – Datenbanksysteme"', table.read_text(encoding="utf-8"))
        before = table.read_text(encoding="utf-8")
        with self.assertRaises(ConfigError):
            cli_add.append_course(root, "WS2026", "dbs", ["x"], "X", "Other")
        self.assertEqual(table.read_text(encoding="utf-8"), before)
        self.assertEqual(cli_add.unique_key("Algo", {"algo"}), "algo-2")


if __name__ == "__main__":
    unittest.main()
