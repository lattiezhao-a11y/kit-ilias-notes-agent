"""pferd_cfg.py: escaping, subset rendering, redownload, auth section, position of `. -exact->`, and parsing with the real PFERD rules."""
import configparser
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from isync import paths, pferd_cfg
from isync.config import Config, ConfigError, Course, Source
from tests.test_config import CFG_ROOT

import tomllib
from tests.fs import POSIX_MODES

VENV_PY = paths.VENV / "bin" / "python"
EVIL = ['A"B', "C\\D", "E (F) [G]", 'X" --> evil', "Algorithmen I", "Ü – Übung 2026-27"]


def course(key, *titles):
    return Course(key, [key], key, True, "dry-run", [Source(t, f"d{i}") for i, t in enumerate(titles)])


def cfg(courses, username="uabcd", mirror="/home/x/ilias mirror", **pferd):
    settings = tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))
    settings["pferd"].update(pferd)
    return Config(Path("/v"), CFG_ROOT, settings, "WS2026", courses, username, Path(mirror), Path("/p"))


def parse(text):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read_string(text)
    return cp


class Render(unittest.TestCase):
    def test_sections_auth_and_defaults(self):
        cp = parse(pferd_cfg.render(cfg([course("algo", "Algorithmen I")]), [course("algo", "Algorithmen I")]))
        self.assertEqual(set(cp.sections()), {"auth:kit", "crawl:discover", "crawl:kit"})
        self.assertEqual(set(cp["auth:kit"]) - set(cp.defaults()), {"type", "username", "keyring_name"})
        self.assertEqual(cp["auth:kit"]["username"], "uabcd")
        self.assertEqual(cp.defaults()["working_dir"], str(Path("/home/x/ilias mirror")))
        self.assertEqual(cp["crawl:kit"]["redownload"], "always-smart")
        self.assertEqual(cp["crawl:kit"]["task_delay"], "0.5")

    def test_full_recheck(self):
        c = [course("algo", "T")]
        self.assertEqual(parse(pferd_cfg.render(cfg(c), c, full_recheck=True))["crawl:kit"]["redownload"], "always")

    def test_rule_order_and_subset(self):
        a, b = course("algo", "Algorithmen I", "Algo Tut"), course("bs", "Betriebssysteme")
        cp = parse(pferd_cfg.render(cfg([a, b]), [a]))
        for sec in ("crawl:discover", "crawl:kit"):
            self.assertEqual(cp[sec]["transform"].strip().splitlines()[0].strip(), ". -exact->")
        rules = [r.strip() for r in cp["crawl:kit"]["transform"].strip().splitlines()]
        self.assertEqual(rules, ['. -exact->', '"Algorithmen I" --> WS2026/algo/d0',
                                 '"Algo Tut" --> WS2026/algo/d1', "(.*) -re-> !"])

    def test_escaping_one_rule_per_title(self):
        c = course("evil", *EVIL)
        rules = parse(pferd_cfg.render(cfg([c]), [c]))["crawl:kit"]["transform"].strip().splitlines()
        self.assertEqual(len(rules), len(EVIL) + 2)

    def test_rejects_impossible_titles_and_missing_username(self):
        for t in ["A\nB", "A/B", " A", ".."]:
            with self.subTest(t=t), self.assertRaises(ConfigError):
                c = course("x", t)
                pferd_cfg.render(cfg([c]), [c])
        with self.assertRaisesRegex(ConfigError, "用户名"):
            pferd_cfg.render(cfg([], username=None), [])


@unittest.skipUnless(VENV_PY.exists(), "需要 VENV 里的 PFERD")
class RealPferdParser(unittest.TestCase):
    def test_pferd_transformer_semantics(self):
        c = course("evil", *EVIL)
        text = pferd_cfg.render(cfg([c]), [c])
        rules = parse(text)["crawl:kit"]["transform"]
        probes = [".", "Algorithmen I/x.pdf", "Algorithmen II/x.pdf", 'A"B/f.pdf', "C\\D/f.pdf",
                  'X" --> evil/f.pdf', "Ü – Übung 2026-27/f.pdf", "Other/f.pdf"]
        code = ("import json,sys\nfrom pathlib import PurePath\nfrom PFERD.transformer import Transformer\n"
                "t=Transformer(sys.argv[1])\n"
                "print(json.dumps([None if (r:=t.transform(PurePath(p))) is None else str(r) "
                "for p in json.loads(sys.argv[2])]))")
        out = subprocess.run([str(VENV_PY), "-I", "-c", code, rules, json.dumps(probes)],
                             capture_output=True, text=True, check=True).stdout
        got = dict(zip(probes, json.loads(out)))
        self.assertEqual(got["."], ".")
        self.assertEqual(got["Algorithmen I/x.pdf"], "WS2026/evil/d4/x.pdf")
        self.assertIsNone(got["Algorithmen II/x.pdf"])
        self.assertEqual(got['A"B/f.pdf'], "WS2026/evil/d0/f.pdf")
        self.assertEqual(got["C\\D/f.pdf"], "WS2026/evil/d1/f.pdf")
        self.assertEqual(got['X" --> evil/f.pdf'], "WS2026/evil/d3/f.pdf")
        self.assertEqual(got["Ü – Übung 2026-27/f.pdf"], "WS2026/evil/d5/f.pdf")
        self.assertIsNone(got["Other/f.pdf"])


class RenderValidation(unittest.TestCase):
    def test_mirror_and_username_edge_whitespace(self):
        for kw in [{"mirror": "/tmp/mirror "}, {"username": " u"}, {"mirror": "/tmp/a\nb"}]:
            with self.subTest(kw=kw), self.assertRaises(ConfigError):
                pferd_cfg.render(cfg([], **kw), [])

    def test_pferd_settings_validated(self):
        hostile = [float("nan"), float("inf"), float("-inf"), -1, 61, 10 ** 310, True, "", "0.5", [1]]
        cases = [({"redownload": v}, "redownload") for v in ["sometimes", "", 1]]
        cases += [({"task_delay": v}, "task_delay") for v in hostile]
        for kw, needle in cases:
            with self.subTest(kw=kw), self.assertRaisesRegex(ConfigError, needle):
                pferd_cfg.render(cfg([], **kw), [])
        c = cfg([])
        del c.settings["pferd"]["task_delay"]
        with self.assertRaisesRegex(ConfigError, r"\[pferd\]\.task_delay"):
            pferd_cfg.render(c, [])

    def test_placeholder_text_inside_values(self):
        cp = parse(pferd_cfg.render(cfg([], mirror="/tmp/@USERNAME@"), []))
        self.assertEqual(cp.defaults()["working_dir"], str(Path("/tmp/@USERNAME@")))
        self.assertEqual(cp["auth:kit"]["username"], "uabcd")


class WritePrivate(unittest.TestCase):
    def test_mode_600_and_replace(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "state" / "pferd.generated.cfg"
            pferd_cfg.write_private(p, "a")
            pferd_cfg.write_private(p, "b")
            self.assertEqual(p.read_text(encoding="utf-8"), "b")
            if POSIX_MODES:
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
            if POSIX_MODES:
                self.assertEqual(stat.S_IMODE(os.stat(p.parent).st_mode), 0o700)
            self.assertEqual(sorted(os.listdir(p.parent)), ["pferd.generated.cfg"])

    def test_symlink_at_old_fixed_temp_name_untouched(self):
        with tempfile.TemporaryDirectory() as t:
            victim = Path(t) / "victim"
            victim.write_text("keep")
            p = Path(t) / "state" / "cfg"
            p.parent.mkdir()
            (p.parent / ".cfg.tmp").symlink_to(victim)
            pferd_cfg.write_private(p, "new")
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep")
            self.assertEqual(p.read_text(encoding="utf-8"), "new")

    def test_existing_symlink_target_untouched(self):
        with tempfile.TemporaryDirectory() as t:
            victim = Path(t) / "victim"
            victim.write_text("keep")
            p = Path(t) / "state" / "cfg"
            p.parent.mkdir()
            p.symlink_to(victim)
            os.chmod(victim, 0o644)
            pferd_cfg.write_private(p, "new")
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep")
            self.assertFalse(p.is_symlink())
            if POSIX_MODES:
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
