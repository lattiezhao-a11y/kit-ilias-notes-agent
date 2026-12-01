"""match_early: steps 0-3 (filtering, duplicates inside the mirror, identical, archive fallback, source relation, locally modified, occupied)."""
import random
import tomllib
import unittest

from isync.config import ConfigError, Course, Source
from isync.match import import_rules, match_early
from isync.scan import LFile, MFile
from tests.test_config import CFG_ROOT

SETTINGS = tomllib.loads((CFG_ROOT / "settings.toml").read_text(encoding="utf-8"))
PREFIX = "Courses/Algo/"


def M(ilias, sha, src="main"):
    name = ilias.rsplit("/", 1)[-1]
    return MFile(f"WS2026/algo/{src}/{ilias}", src, ilias, name, "." + name.rsplit(".", 1)[-1].lower(), 10, sha)


def L(rel, sha, cat="Vorlesung"):
    name = rel.rsplit("/", 1)[-1]
    return LFile(rel, name, "." + name.rsplit(".", 1)[-1].lower(), 10, sha, cat)


def C(**src):
    return Course("algo", ["Algo"], "Algo", True, "dry-run", [Source("Algorithmen I", "main", **src), Source("T", "tut")])


def prov(m, sha, local, via="identical"):
    return {m.mirror_path: {"sha256": sha, "local_path": PREFIX + local, "via": via, "run_id": "r"}}


def run(ms, ls, archive=(), state=None, course=None, mcat=lambda m: "Vorlesung", prefix=PREFIX):
    e = match_early(ms, ls, set(archive), state or {}, course or C(), SETTINGS, mcat, prefix)
    return {i.m.mirror_path: i for i in e.items}, [m.mirror_path for m in e.rest], e.claimed


class Filter(unittest.TestCase):
    def test_ignore_skip_and_noise(self):
        ms = [M("Übung 3/Submission/abgabe.pdf", "a"), M("x.zip", "b"), M("index.html", "c"), M("Abgabe/y.pdf", "d"),
              M("ok.PDF", "e")]
        items, rest, _ = run(ms, [], course=C(ignore_patterns=["(^|/)abgabe/"]))
        st = {k.split("/main/")[1]: v.status for k, v in items.items()}
        self.assertEqual(st, {"Übung 3/Submission/abgabe.pdf": "ignored", "x.zip": "skipped_ext",
                              "index.html": "ignored", "Abgabe/y.pdf": "ignored"})
        self.assertEqual(rest, ["WS2026/algo/main/ok.PDF"])

    def test_source_pattern_only_for_that_source(self):
        items, rest, _ = run([M("Korrektur/y.pdf", "d", src="tut")], [], course=C(ignore_patterns=["korrektur"]))
        self.assertEqual(rest, ["WS2026/algo/tut/Korrektur/y.pdf"])

    def test_import_rules_validated(self):
        bad = [{"auto_ext": "pdf"}, {"auto_ext": []}, {"auto_ext": [".PDF"]}, {"ignore_ext": [".pdf"]},
               {"auto_ext": [".pdf\n"]}, {"auto_ext": [True]}, {"ignore_patterns": "Submission"},
               {"ignore_patterns": [""]}, {"ignore_patterns": [True]}, {"ignore_patterns": ["("]}]
        for imp in bad:
            with self.subTest(imp=imp), self.assertRaises(ConfigError):
                import_rules({"import": {**SETTINGS["import"], **imp}})
        for key in ("auto_ext", "ignore_ext", "ignore_patterns"):
            with self.subTest(missing=key), self.assertRaises(ConfigError):
                import_rules({"import": {k: v for k, v in SETTINGS["import"].items() if k != key}})
        with self.assertRaises(ConfigError):
            import_rules({})
        with self.assertRaises(ConfigError):
            run([M("a.pdf", "s")], [], course=C(ignore_patterns=[""]))


class Early(unittest.TestCase):
    def test_identical_anywhere(self):
        ms = [M("Folien/10-CPU-Caches.pdf", "s1"), M("a.pdf", "s2"), M("b.pdf", "s3"), M("c.pdf", "s4")]
        ls = [L("Vorlesung/_10-CPU-Caches.pdf", "s1"), L("_neu/a.pdf", "s2", "_neu"), L("root.pdf", "s3", "其他"),
              L("Eigene/sub/c.pdf", "s4", "其他")]
        items, rest, _ = run(ms, ls)
        self.assertEqual({i.status for i in items.values()}, {"identical"})
        self.assertEqual(items["WS2026/algo/main/Folien/10-CPU-Caches.pdf"].target.rel_path,
                         "Vorlesung/_10-CPU-Caches.pdf")

    def test_pick_identical_target_tiebreaks(self):
        m = M("Folien/04.pdf", "s")
        ls = [L("b/04.pdf", "s", "其他"), L("Vorlesung/04.pdf", "s"), L("a/04.pdf", "s", "其他")]
        self.assertEqual(run([m], ls)[0][m.mirror_path].target.rel_path, "Vorlesung/04.pdf")
        self.assertEqual(run([m], ls, mcat=lambda _: "其他")[0][m.mirror_path].target.rel_path, "a/04.pdf")

    def test_pick_identical_target_deterministic(self):
        m = M("Blatt 06 Loesung.pdf", "s")
        ls = [L("Uebung/Original/Blatt 06 Loesung 25.pdf", "s", "Uebung"), L("Uebung/Original/Blatt 06 Loesung.pdf", "s", "Uebung")]
        for order in (ls, ls[::-1]):
            self.assertEqual(run([m], order)[0][m.mirror_path].target.rel_path, "Uebung/Original/Blatt 06 Loesung.pdf")

    def test_mirror_duplicates(self):
        items, rest, _ = run([M("B/x.pdf", "s"), M("A/x.pdf", "s")], [])
        self.assertEqual(rest, ["WS2026/algo/main/A/x.pdf"])
        self.assertEqual(items["WS2026/algo/main/B/x.pdf"].of, "WS2026/algo/main/A/x.pdf")

    def test_duplicate_before_identical_and_filtered_first(self):
        items, _, _ = run([M("A/x.pdf", "s"), M("B/x.pdf", "s")], [L("Vorlesung/x.pdf", "s")])
        self.assertEqual((items["WS2026/algo/main/A/x.pdf"].status, items["WS2026/algo/main/B/x.pdf"].status),
                         ("identical", "duplicate"))
        items, rest, _ = run([M("A/Submission/x.pdf", "s"), M("B/x.pdf", "s")], [])
        self.assertEqual((items["WS2026/algo/main/A/Submission/x.pdf"].status, rest),
                         ("ignored", ["WS2026/algo/main/B/x.pdf"]))

    def test_archive_rollback(self):
        m = M("04.pdf", "old")
        items, rest, _ = run([m], [L("Vorlesung/04.pdf", "cur")], archive={"old"},
                             state={"provenance": prov(m, "cur", "Vorlesung/04.pdf")})
        self.assertEqual((items[m.mirror_path].status, items[m.mirror_path].kind), ("suspect_update", "archive"))
        items, _, _ = run([m], [L("Vorlesung/x.pdf", "old")], archive={"old"})
        self.assertEqual(items[m.mirror_path].status, "identical")

    def test_provenance_branches(self):
        m = M("04.pdf", "new")
        cases = [("Vorlesung/04.pdf", "base", "base", "updated"), ("Vorlesung/04.pdf", "annot", "base", "conflict_local_modified")]
        for local, lsha, psha, want in cases:
            with self.subTest(want=want):
                items, _, claimed = run([m], [L(local, lsha)], state={"provenance": prov(m, psha, local)})
                self.assertEqual((items[m.mirror_path].status, claimed), (want, {local}))

    def test_local_modified_remote_unchanged(self):
        m = M("04.pdf", "base")
        items, _, claimed = run([m], [L("Vorlesung/04_annotated.pdf", "annot")],
                                state={"provenance": prov(m, "base", "Vorlesung/04_annotated.pdf", via="new")})
        self.assertEqual((items[m.mirror_path].status, claimed), ("local_modified", {"Vorlesung/04_annotated.pdf"}))

    def test_local_removed_remote_unchanged_is_dismissed(self):
        m = M("04.pdf", "base")
        items, rest, _ = run([m], [], state={"provenance": prov(m, "base", "Vorlesung/04.pdf")})
        self.assertEqual((items[m.mirror_path].status, rest), ("dismissed", []))

    def test_removed_and_changed_falls_through(self):
        m = M("04.pdf", "new")
        items, rest, _ = run([m], [], state={"provenance": prov(m, "base", "Vorlesung/04.pdf")})
        self.assertEqual((items, rest), ({}, [m.mirror_path]))

    def test_local_modified_and_conflict_claim(self):
        a, b, c = M("A/04.pdf", "base"), M("B/04.pdf", "n2"), M("C/05.pdf", "n3")
        st = {"provenance": {**prov(a, "base", "Vorlesung/04.pdf"), **prov(b, "base", "Vorlesung/04.pdf"),
                             **prov(c, "base5", "Vorlesung/05.pdf")}}
        items, rest, claimed = run([a, b, c], [L("Vorlesung/04.pdf", "annot"), L("Vorlesung/05.pdf", "edited")], state=st)
        self.assertEqual(items[a.mirror_path].status, "local_modified")
        self.assertEqual(items[c.mirror_path].status, "conflict_local_modified")
        self.assertEqual((rest, claimed), ([b.mirror_path], {"Vorlesung/04.pdf", "Vorlesung/05.pdf"}))

    def test_prefix_without_trailing_slash(self):
        m = M("04.pdf", "base")
        items, _, _ = run([m], [L("Vorlesung/04.pdf", "annot")], state={"provenance": prov(m, "base", "Vorlesung/04.pdf")},
                          prefix="Courses/Algo")
        self.assertEqual(items[m.mirror_path].status, "local_modified")

    def test_claimed_once(self):
        a, b = M("A/04.pdf", "n1"), M("B/04.pdf", "n2")
        st = {"provenance": {**prov(a, "base", "Vorlesung/04.pdf"), **prov(b, "base", "Vorlesung/04.pdf")}}
        items, rest, claimed = run([a, b], [L("Vorlesung/04.pdf", "base")], state=st)
        self.assertEqual(items[a.mirror_path].status, "updated")
        self.assertEqual(rest, [b.mirror_path])

    def test_order_independent(self):
        ms = [M(f"d{i}/f{i % 3}.pdf", f"s{i % 5}") for i in range(10)]
        ls = [L(f"Vorlesung/f{i}.pdf", f"s{i}") for i in range(2)] + [L("x/f0.pdf", "s0", "其他")]
        st = {"provenance": prov(ms[3], "old3", "Vorlesung/f1x.pdf") | prov(ms[4], "s4", "Vorlesung/gone.pdf")}
        ls.append(L("Vorlesung/f1x.pdf", "old3"))

        def snap(r):
            return {k: (v.status, v.of, v.target and v.target.rel_path) for k, v in r[0].items()}, r[1], r[2]
        want = snap(run(ms, ls, archive={"s2"}, state=st))
        for seed in range(5):
            random.Random(seed).shuffle(ms)
            random.Random(seed).shuffle(ls)
            self.assertEqual(snap(run(ms, ls, archive={"s2"}, state=st)), want)


if __name__ == "__main__":
    unittest.main()
