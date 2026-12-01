"""match(): steps 4-7 and combinations (dismissed, name_exact 1:1 / 1:many / many:1, fuzzy only yields suspect, new, occupied, .md is never a target)."""
import random
import unittest

from isync.config import ConfigError
from isync.match_late import match
from tests.test_match_early import SETTINGS, PREFIX, C, L, M, prov


def run(ms, ls, state=None, mcat=lambda m: "Vorlesung", reimport=False, settings=SETTINGS, archive=()):
    out = match(ms, ls, set(archive), state or {}, C(), settings, mcat, PREFIX, reimport)
    assert len(out) == len(ms)
    return {i.m.mirror_path.split("/main/")[1]: i for i in out}


class Late(unittest.TestCase):
    def test_prd_examples(self):
        got = run([M("10-CPU-Caches.pdf", "new"), M("blatt_06.pdf", "b"), M("Blatt 07.pdf", "c"), M("13_summary.pdf", "d")],
                  [L("Vorlesung/_10-CPU-Caches.pdf", "old"), L("Uebung/Original/Blatt 06 Loesung.pdf", "x", "Uebung"),
                   L("Uebung/Original/Blatt 06.pdf", "y", "Uebung")])
        self.assertEqual((got["10-CPU-Caches.pdf"].status, got["10-CPU-Caches.pdf"].target.rel_path),
                         ("updated", "Vorlesung/_10-CPU-Caches.pdf"))
        self.assertEqual(got["blatt_06.pdf"].status, "updated")
        self.assertEqual(got["blatt_06.pdf"].target.rel_path, "Uebung/Original/Blatt 06.pdf")
        self.assertEqual(got["Blatt 07.pdf"].status, "new")
        self.assertEqual(got["13_summary.pdf"].status, "new")

    def test_one_to_many_by_category_and_claimed(self):
        ls = [L("Vorlesung/04_hashing.pdf", "a"), L("Uebung/Original/04_hashing.pdf", "b", "Uebung")]
        got = run([M("Folien/04_hashing.pdf", "n"), M("Folien/04_hashing-x.pdf", "q")], ls)
        self.assertEqual(got["Folien/04_hashing.pdf"].target.rel_path, "Vorlesung/04_hashing.pdf")
        self.assertEqual([c.rel_path for c in got["Folien/04_hashing-x.pdf"].candidates],
                         ["Uebung/Original/04_hashing.pdf"])
        ls = [L("Vorlesung/04.pdf", "a"), L("Uebung/Original/04.pdf", "b", "Uebung")]
        two = [L("Vorlesung/a/04.pdf", "a"), L("Vorlesung/b/04.pdf", "b")]
        self.assertEqual(run([M("04.pdf", "n")], two)["04.pdf"].status, "suspect_update")
        got = run([M("Folien/04.pdf", "n")], ls, mcat=lambda m: "其他")
        self.assertEqual((got["Folien/04.pdf"].status, len(got["Folien/04.pdf"].candidates)), ("suspect_update", 2))

    def test_category_pick_target_already_claimed(self):
        a = M("x/04.pdf", "n1")
        st = {"provenance": prov(a, "base", "Vorlesung/04.pdf")}
        ls = [L("Vorlesung/04.pdf", "base"), L("Uebung/Original/04.pdf", "b", "Uebung")]
        got = run([a, M("y/04.pdf", "n2")], ls, state=st)
        self.assertEqual(got["x/04.pdf"].status, "updated")
        self.assertEqual((got["y/04.pdf"].status, got["y/04.pdf"].target.rel_path), ("updated", "Uebung/Original/04.pdf"))

    def test_many_to_one_all_suspect(self):
        got = run([M("K1/slides.pdf", "a"), M("K2/slides.pdf", "b")], [L("Vorlesung/slides.pdf", "c")])
        self.assertEqual({i.status for i in got.values()}, {"suspect_update"})

    def test_fuzzy_never_updated(self):
        got = run([M("Kapitel 4 Sortieralgorithmen-x.pdf", "n")], [L("Vorlesung/Kapitel 4 Sortieralgorithmen.pdf", "o")])
        i = got["Kapitel 4 Sortieralgorithmen-x.pdf"]
        self.assertEqual((i.status, i.kind), ("suspect_update", "name_fuzzy"))

    def test_delivered_then_deleted_and_reimport(self):
        m = M("x.pdf", "n")
        st = {"delivered": {"n": {"local_path": PREFIX + "_neu/x.pdf", "run_id": "r"}},
              "provenance": prov(m, "n", "_neu/x.pdf", via="new")}
        self.assertEqual(run([m], [], state=st)["x.pdf"].status, "dismissed")
        self.assertEqual(run([m], [], state=st, reimport=True)["x.pdf"].status, "new")
        st.pop("provenance")
        self.assertEqual(run([m], [], state=st)["x.pdf"].status, "dismissed")

    def test_review3_with_delivered(self):
        m = M("04.pdf", "base")
        st = {"provenance": prov(m, "base", "Vorlesung/04.pdf", via="new"),
              "delivered": {"base": {"local_path": PREFIX + "Vorlesung/04.pdf", "run_id": "r"}}}
        got = run([m], [L("Vorlesung/04.pdf", "annotated")], state=st)
        self.assertEqual(got["04.pdf"].status, "local_modified")

    def test_local_matching_any_mirror_not_candidate(self):
        got = run([M("A/04.pdf", "n"), M("B/other.pdf", "loc")], [L("Vorlesung/04.pdf", "loc")])
        self.assertEqual(got["A/04.pdf"].status, "new")
        self.assertEqual(got["B/other.pdf"].status, "identical")

    def test_root_and_neu_can_be_targets_md_never(self):
        got = run([M("Vorlesung_SS26.pdf", "n"), M("notes.pdf", "m")],
                  [L("Vorlesung_SS26.pdf", "o", "其他"), L("notes.md", "x", "其他")])
        self.assertEqual(got["Vorlesung_SS26.pdf"].target.rel_path, "Vorlesung_SS26.pdf")
        self.assertEqual(got["notes.pdf"].status, "new")
        got = run([M("a.pdf", "n")], [L("_neu/a.pdf", "o", "_neu")])
        self.assertEqual(got["a.pdf"].status, "updated")

    def test_conflict_object_not_reclaimed(self):
        a = M("A/04.pdf", "n1")
        st = {"provenance": prov(a, "base", "Vorlesung/04.pdf")}
        got = run([a, M("B/04.pdf", "n2")], [L("Vorlesung/04.pdf", "annot")], state=st)
        self.assertEqual(got["A/04.pdf"].status, "conflict_local_modified")
        self.assertEqual(got["B/04.pdf"].status, "new")

    def test_empty_name_key_never_matches(self):
        got = run([M("v2.pdf", "n")], [L("Vorlesung/final.pdf", "o")])
        self.assertEqual(got["v2.pdf"].status, "new")

    def test_threshold_validated(self):
        for v in [float("nan"), float("inf"), float("-inf"), -1, 1.5, 0.1, True, "0.8", ""]:
            bad = {**SETTINGS, "match": {"fuzzy_threshold": v}}
            with self.subTest(v=v), self.assertRaises(ConfigError):
                run([M("a.pdf", "n")], [], settings=bad)
        for bad in [{k: v for k, v in SETTINGS.items() if k != "match"}, {**SETTINGS, "match": {}}]:
            with self.assertRaises(ConfigError):
                run([M("a.pdf", "n")], [], settings=bad)
        for v in (0.5, 1.0):
            run([M("a.pdf", "n")], [], settings={**SETTINGS, "match": {"fuzzy_threshold": v}})

    def test_blatt06_only_loesung_local(self):
        got = run([M("blatt_06.pdf", "n")], [L("Uebung/Original/Blatt 06 Loesung.pdf", "o", "Uebung")])
        self.assertNotEqual(got["blatt_06.pdf"].status, "updated")

    def test_filtered_mirror_sha_excludes_local(self):
        got = run([M("Submission/04.pdf", "loc"), M("04.pdf", "n")], [L("Vorlesung/04.pdf", "loc")])
        self.assertEqual((got["Submission/04.pdf"].status, got["04.pdf"].status), ("ignored", "new"))

    def test_conflict_claim_excluded_from_fuzzy(self):
        a = M("A/Kapitel 4 Sortieralgorithmen.pdf", "n1")
        st = {"provenance": prov(a, "base", "Vorlesung/Kapitel 4 Sortieralgorithmen.pdf")}
        got = run([a, M("B/Kapitel 4 Sortieralgorithmen-x.pdf", "n2")],
                  [L("Vorlesung/Kapitel 4 Sortieralgorithmen.pdf", "annot")], state=st)
        self.assertEqual(got["B/Kapitel 4 Sortieralgorithmen-x.pdf"].status, "new")

    def test_shuffled_inputs_same_result(self):
        ms = [M(f"d{i}/Blatt {i % 4}.pdf", f"s{i}") for i in range(9)] + [M("x/Blatt 1-a.pdf", "z")]
        ls = [L(f"Uebung/Original/Blatt {i}.pdf", f"o{i}", "Uebung") for i in range(3)] + [L("Vorlesung/Blatt 1.pdf", "v")]

        def snap(r):
            return {k: (v.status, v.target and v.target.rel_path, [c.rel_path for c in v.candidates]) for k, v in r.items()}
        want = snap(run(ms, ls))
        for seed in range(5):
            random.Random(seed).shuffle(ms)
            random.Random(seed).shuffle(ls)
            self.assertEqual(snap(run(ms, ls)), want)


if __name__ == "__main__":
    unittest.main()
