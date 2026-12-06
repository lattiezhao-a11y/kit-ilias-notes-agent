"""install.py: full install, --code-only keeps translated files, settings and course tables are never overwritten."""
import shutil
import tempfile
import unittest
from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("install", ROOT / "install.py")
inst = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inst)


class Install(unittest.TestCase):
    def test_full_then_code_only(self):
        v = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, v)
        inst.install(v)
        cc = v / ".claude/skills/course-consolidate"
        self.assertTrue((cc / "scripts/note_audit.py").exists())
        self.assertTrue((v / ".agents/skills/ilias-sync/scripts/ilias_sync.py").exists())
        self.assertTrue((v / ".claude/skills/ilias-sync/settings.toml").exists())
        self.assertFalse((v / ".agents/skills/ilias-sync/settings.toml").exists())
        self.assertFalse(any(p.name == "__pycache__" for p in v.rglob("*")))
        (cc / "SKILL.md").write_text("translated", encoding="utf-8")
        (cc / "references/cold-read.md").write_text("translated", encoding="utf-8")
        (v / ".claude/skills/ilias-sync/settings.toml").write_text("mine", encoding="utf-8")
        (cc / "scripts/note_audit.py").write_text("old", encoding="utf-8")
        inst.install(v, code_only=True)
        self.assertEqual((cc / "SKILL.md").read_text(encoding="utf-8"), "translated")
        self.assertEqual((cc / "references/cold-read.md").read_text(encoding="utf-8"), "translated")
        self.assertEqual((v / ".claude/skills/ilias-sync/settings.toml").read_text(encoding="utf-8"), "mine")
        self.assertNotEqual((cc / "scripts/note_audit.py").read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
