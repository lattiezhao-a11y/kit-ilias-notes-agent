"""lang_detect: German/English guess from lecture text, and writing note_language into the course table."""
import shutil
import tempfile
import unittest
from pathlib import Path

from isync import config, lang_detect
from isync.config import ConfigError
from tests.fixtures import ALGO_TABLE

DE = "Der Algorithmus ist nicht stabil, und die Laufzeit wird mit der Eingabe größer. " * 12
EN = "The algorithm is not stable, and the running time grows with the size of the input. " * 12


class Detect(unittest.TestCase):
    def test_languages(self):
        self.assertEqual(lang_detect.detect(DE), "Deutsch")
        self.assertEqual(lang_detect.detect(EN), "English")

    def test_too_little_or_mixed(self):
        self.assertIsNone(lang_detect.detect("Der Algorithmus. The algorithm."))
        self.assertIsNone(lang_detect.detect(DE + EN))


class Write(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        self.table = self.d / "WS2026.toml"
        self.table.write_text(ALGO_TABLE, encoding="utf-8")

    def parse(self):
        return config.parse_course_table(config.tomllib.loads(self.table.read_text(encoding="utf-8")), "WS2026", "t")

    def test_insert_then_replace(self):
        lang_detect.set_note_language(self.table, "algo", "Deutsch", "WS2026")
        self.assertEqual(self.parse()[0].note_language, "Deutsch")
        lang_detect.set_note_language(self.table, "algo", "English", "WS2026")
        self.assertEqual(self.parse()[0].note_language, "English")
        self.assertEqual(self.table.read_text(encoding="utf-8").count("note_language"), 1)

    def test_unknown_key_and_bad_value_leave_table_unchanged(self):
        before = self.table.read_text(encoding="utf-8")
        with self.assertRaises(ConfigError):
            lang_detect.set_note_language(self.table, "nope", "Deutsch", "WS2026")
        with self.assertRaises(ConfigError):
            lang_detect.set_note_language(self.table, "algo", "course", "WS2026")
        self.assertEqual(self.table.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
