"""isync.i18n: language selection via STUDY_NOTES_LANG."""
import os
import unittest
from unittest import mock

from isync import i18n


class LangTest(unittest.TestCase):
    def test_zh(self):
        with mock.patch.dict(os.environ, {"STUDY_NOTES_LANG": "zh"}):
            self.assertEqual(i18n.lang(), "zh")
            self.assertEqual(i18n.L("中文", "English"), "中文")

    def test_en(self):
        with mock.patch.dict(os.environ, {"STUDY_NOTES_LANG": "en"}):
            self.assertEqual(i18n.lang(), "en")
            self.assertEqual(i18n.L("中文", "English"), "English")

    def test_unknown_falls_back_to_en(self):
        with mock.patch.dict(os.environ, {"STUDY_NOTES_LANG": "fr"}):
            self.assertEqual(i18n.lang(), "en")
            self.assertEqual(i18n.L("中文", "English"), "English")


if __name__ == "__main__":
    unittest.main()
