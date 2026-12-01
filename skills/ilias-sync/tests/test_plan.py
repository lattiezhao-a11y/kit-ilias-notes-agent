"""plan.py: downgrade order row by row, bulk-threshold boundary, confirmation override, target path and category, remote disappearance."""
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from isync import layout, plan
from isync.classify import classify_rules
from isync.config import ConfigError
from isync.match import Item
from tests.fixtures import course, make_files
from tests.test_config import CFG_ROOT
from tests.test_match_early import L, M

SETTINGS = tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))
G = plan.guard_settings(SETTINGS)
OK = dict(cli_dry_run=False, fetch_ok=True, has_snapshot=True, missing=[], folder_exists=True, ambiguous=False,
          bulk=False, confirmed=False)


def items(u, i):
    return [Item(M(f"u{k}.pdf", f"u{k}"), "updated") for k in range(u)] + \
        [Item(M(f"i{k}.pdf", f"i{k}"), "identical") for k in range(i)]


class Mode(unittest.TestCase):
    def test_order_rows(self):
        apply = course(mode="apply")
        rows = [("cli_dry_run", dict(cli_dry_run=True)), ("fetch_failed", dict(fetch_ok=False)),
                ("no_known_snapshot", dict(has_snapshot=False)), ("not_in_favorites", dict(missing=["tut"])),
                ("local_folder_missing", dict(folder_exists=False)), ("layout_ambiguous", dict(ambiguous=True)),
                ("bulk_update_guard", dict(bulk=True))]
        for reason, kw in rows:
            with self.subTest(reason=reason):
                self.assertEqual(plan.effective_mode(apply, **{**OK, **kw}), ("dry-run", reason))
        self.assertEqual(plan.effective_mode(course(mode="dry-run"), **{**OK, "fetch_ok": False}),
                         ("dry-run", "course_dry_run"))
        self.assertEqual(plan.effective_mode(apply, **{**OK, "bulk": True, "confirmed": True}), ("apply", None))
        self.assertEqual(plan.effective_mode(apply, **OK), ("apply", None))

    def test_bulk_thresholds(self):
        self.assertFalse(plan.bulk_triggered(items(5, 100), G))
        self.assertTrue(plan.bulk_triggered(items(6, 100), G))
        self.assertTrue(plan.bulk_triggered(items(3, 2), G))
        self.assertFalse(plan.bulk_triggered(items(2, 0), G))
        self.assertFalse(plan.bulk_triggered(items(3, 3), G))

    def test_guard_settings_validated(self):
        for k, v in [("bulk_update_max", 5.5), ("bulk_update_max", -1), ("bulk_update_min", 0), ("bulk_update_ratio", 2),
                     ("bulk_update_ratio", float("nan")), ("bulk_update_min", True), ("bulk_update_max", "5")]:
            with self.subTest(k=k, v=v), self.assertRaises(ConfigError):
                plan.guard_settings({**SETTINGS, "guard": {**SETTINGS["guard"], k: v}})
        with self.assertRaises(ConfigError):
            plan.guard_settings({})


class Entries(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        root = self.tmp / "Algo"
        make_files(root, {"Vorlesung/04.pdf": "old"})
        self.c = course(folder="Algo")
        self.lay = layout.resolve(root, SETTINGS, self.c)

    def test_categories_and_destinations(self):
        target = L("Vorlesung/04.pdf", "old")
        its = [Item(M("Folien/04.pdf", "n"), "updated", target=target), Item(M("Übungsblätter/b1.pdf", "b"), "new"),
               Item(M("Klausur/k.pdf", "k"), "new"), Item(M("x.pdf", "x"), "suspect_update", candidates=[target]),
               Item(M("y.zip", "y"), "skipped_ext"), Item(M("Kap/04.pdf", "z"), "new")]
        got = {e.item.m.mirror_path.split("/main/")[1]: (e.category, e.dest) for e in
               plan.build_entries(its, self.c, self.lay, classify_rules(SETTINGS))}
        self.assertEqual(got, {"Folien/04.pdf": ("Vorlesung", "Vorlesung/04.pdf"),
                               "Übungsblätter/b1.pdf": ("Uebung", "Uebung/Original/b1.pdf"),
                               "Klausur/k.pdf": ("_neu", "_neu/k.pdf"), "x.pdf": ("_neu", "_neu/x.pdf"),
                               "y.zip": (None, None), "Kap/04.pdf": ("_neu", "_neu/Kap__04.pdf")})

    def test_remote_gone(self):
        snap = {"pferd_warnings": 0}
        self.assertEqual(plan.remote_gone(["b", "a"], snap), ["a", "b"])
        self.assertIsNone(plan.remote_gone(["a"], {"pferd_warnings": 2}))
        self.assertIsNone(plan.remote_gone(["a"], None))


if __name__ == "__main__":
    unittest.main()
