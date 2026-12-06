"""note_style.py: effective note language (course table > global) and link style."""
import shutil
import tempfile
import unittest
from pathlib import Path

import note_style as ns

TABLE = '''schema = 1
semester = "WS2026"

[[course]]
key = "algo"
local_folder = "Algo"
{extra}
'''


class Resolve(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.v)
        self.cfg = self.v / ".claude/skills/ilias-sync"
        (self.cfg / "courses").mkdir(parents=True)

    def setup(self, settings, extra=""):
        (self.cfg / "settings.toml").write_text('active_semester = "WS2026"\n' + settings, encoding="utf-8")
        (self.cfg / "courses/WS2026.toml").write_text(TABLE.format(extra=extra), encoding="utf-8")

    def res(self, folder="Algo"):
        return ns.resolve(self.v, self.v / "Courses" / folder)[:3]

    def test_course_field_wins(self):
        self.setup('note_language = "中文"\nlink_style = "obsidian"\n', 'note_language = "Deutsch"')
        self.assertEqual(self.res(), ("Deutsch", "obsidian", "algo"))

    def test_global_value(self):
        self.setup('note_language = "中文"\n')
        self.assertEqual(self.res(), ("中文", "markdown", "algo"))

    def test_course_mode_without_field_is_unknown(self):
        self.setup('note_language = "course"\n')
        self.assertEqual(self.res(), (None, "markdown", "algo"))
        self.assertEqual(self.res("Other"), (None, "markdown", None))
        self.assertEqual(ns.main(["--vault", str(self.v), str(self.v / "Courses/Algo")]), 3)

    def test_bad_link_style(self):
        self.setup('link_style = "wiki"\n')
        self.assertEqual(ns.main(["--vault", str(self.v), str(self.v / "Courses/Algo")]), 2)

    def test_style_file(self):
        self.assertEqual(ns.style_file(self.v), ns.DEFAULT_STYLE)
        self.assertTrue(ns.DEFAULT_STYLE.exists())
        own = self.v / ".claude/skills/course-consolidate/note-style.md"
        own.parent.mkdir(parents=True)
        own.write_text("# mine\n", encoding="utf-8")
        self.assertEqual(ns.style_file(self.v), own)

    def test_style_setup_line(self):
        import contextlib, io
        self.setup('note_language = "English"\n')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ns.main(["--vault", str(self.v), str(self.v / "Courses/Algo")])
        self.assertIn("style_setup=needed", out.getvalue())
        own = self.v / ".claude/skills/course-consolidate/note-style.md"
        own.parent.mkdir(parents=True)
        own.write_text("# mine\n", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ns.main(["--vault", str(self.v), str(self.v / "Courses/Algo")])
        self.assertNotIn("style_setup", out.getvalue())


if __name__ == "__main__":
    unittest.main()
