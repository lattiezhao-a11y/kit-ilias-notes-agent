"""names.py: example cases, diacritics, copy markers, version tokens, fuzzy similarity, safe filenames."""
import random
import re
import unittest

from isync.names import fuzzy_similar, name_key, safe_filename


class NameKey(unittest.TestCase):
    def test_tech_examples(self):
        cases = {
            "_10-CPU-Caches.pdf": "10 cpu caches",
            "10-CPU-Caches.pdf": "10 cpu caches",
            "Blatt 06 Loesung.pdf": "blatt 6 loesung",
            "blatt_06.pdf": "blatt 6",
            "Blatt 06 Loesung 25.pdf": "blatt 6 loesung 25",
            "04_hashing_v2.pdf": "4 hashing",
            "tutorial-01-solution.pdf": "tutorial 1 solution",
        }
        for name, key in cases.items():
            with self.subTest(name=name):
                self.assertEqual(name_key(name), key)

    def test_umlauts_and_decomposed_forms(self):
        self.assertEqual(name_key("Übung Lösung Größe.pdf"), "uebung loesung groesse")
        self.assertEqual(name_key("Übung.pdf"), "uebung")
        self.assertEqual(name_key("Uebung.pdf"), name_key("Übung.pdf"))

    def test_copy_marks(self):
        for n in ["slides (1).pdf", "slides - Kopie.pdf", "slides copy.pdf", "slides (2) (1).pdf"]:
            with self.subTest(n=n):
                self.assertEqual(name_key(n), "slides")

    def test_version_tokens_and_split(self):
        self.assertEqual(name_key("Blatt06_final_korrigiert.pdf"), "blatt 6")
        self.assertEqual(name_key("skript-rev3-NEU.pdf"), "skript")
        self.assertEqual(name_key("v2.pdf"), "")
        self.assertEqual(name_key("blatt007a.pdf"), "blatt 7 a")

    def test_unicode_digits(self):
        self.assertEqual(name_key("Blatt ❶.pdf"), "blatt 1")
        self.assertEqual(name_key("Blatt❶.pdf"), "blatt 1")
        self.assertEqual(name_key("Blatt ٠٦.pdf"), "blatt 6")

    def test_prd_non_matches(self):
        self.assertNotEqual(name_key("blatt_06.pdf"), name_key("Blatt 06 Loesung.pdf"))
        self.assertNotEqual(name_key("Blatt 07.pdf"), name_key("Blatt 06.pdf"))


class Fuzzy(unittest.TestCase):
    def k(self, a, b):
        return fuzzy_similar(name_key(a), name_key(b), 0.85)

    def test_number_must_match(self):
        self.assertFalse(self.k("Blatt 6.pdf", "Blatt 7.pdf"))
        self.assertFalse(self.k("slides hashing.pdf", "slides hashing 2026.pdf"))

    def test_one_extra_word_is_similar(self):
        """A variant with one extra short word matches; one extra long word (0.8 < 0.85) does not."""
        self.assertFalse(self.k("04_hashing-slides.pdf", "04_hashing-slides-handout.pdf"))
        self.assertTrue(self.k("Kapitel 4 Sortieralgorithmen.pdf", "Kapitel 4 Sortieralgorithmen-x.pdf"))

    def test_default_threshold(self):
        self.assertTrue(fuzzy_similar("kapitel 4 sortieralgorithmen", "kapitel 4 sortieralgorithmen x"))

    def test_equal_is_not_fuzzy(self):
        self.assertFalse(fuzzy_similar("4 hashing", "4 hashing", 0.85))


class SafeFilename(unittest.TestCase):
    def test_traversal_and_hidden(self):
        self.assertEqual(safe_filename("../x.pdf"), "-x.pdf")
        self.assertEqual(safe_filename(".hidden.pdf"), "hidden.pdf")
        self.assertEqual(safe_filename("a/b\\c:d.pdf"), "a-b-c-d.pdf")

    def test_control_chars_and_trailing_dots(self):
        self.assertEqual(safe_filename("a\nb\x00c.pdf"), "abc.pdf")
        self.assertEqual(safe_filename("  name.pdf.. "), "name.pdf")

    def test_empty_names(self):
        for n in ["", ".", "..", " \n ", "..."]:
            with self.subTest(n=n):
                out = safe_filename(n)
                self.assertRegex(out, r"^unnamed-[0-9a-f]{8}$")

    def test_long_name_truncated_keeps_ext(self):
        out = safe_filename("ä" * 300 + ".pdf")
        self.assertLessEqual(len(out.encode("utf-8")), 200)
        self.assertRegex(out, r"~[0-9a-f]{8}\.pdf$")
        self.assertTrue(out.startswith("ää"))

    def test_normal_name_unchanged(self):
        self.assertEqual(safe_filename("Blatt 06 Lösung.pdf"), "Blatt 06 Lösung.pdf")

    def test_invariants_on_adversarial_names(self):
        names = [". notes.pdf", "notes. .", " . .x. . ", "a" * 197 + ".讲义", "ü" * 150 + ".pdf",
                 "../../etc/passwd", "\x00\n.pdf", "name\u200b.pdf", "x" * 500]
        for n in names:
            with self.subTest(n=n[:30]):
                out = safe_filename(n)
                self.assertLessEqual(len(out.encode("utf-8")), 200)
                self.assertTrue(out)
                self.assertFalse(out[0] in ". \t" or out[-1] in ". \t", out)
                self.assertNotIn("/", out)

    def test_property_invariants(self):
        rng = random.Random(4)
        alphabet = "a讲ü. \t\x00\n/\\:❶-_~\u0308" + "x" * 5
        samples = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 260))) for _ in range(400)]
        for n in samples + ["..\x00", "a" * 197 + ".课程讲义附件一", "a" * 10 + "." + "讲" * 70,
                            "U\x00\u0308bung.pdf", "stemislong." + "e" * 190]:
            out = safe_filename(n)
            self.assertLessEqual(len(out.encode("utf-8")), 200, repr(n))
            self.assertNotIn(out, ("", ".", ".."))
            self.assertIsNone(re.search(r"[\x00-\x1f\x7f/\\:]", out), repr(n))
            self.assertFalse(out[0] in ". \t" or out[-1] in ". \t", repr(n))
            self.assertEqual(safe_filename(out), out, repr(n))

    def test_extension_kept_when_it_fits(self):
        for ext in [".pdf", ".讲义", ".课程讲义附件一"]:
            with self.subTest(ext=ext):
                self.assertTrue(safe_filename("a" * 197 + ext).endswith(ext))
        self.assertRegex(safe_filename("..\x00"), r"^unnamed-[0-9a-f]{8}$")
        self.assertEqual(safe_filename("U\x00\u0308bung.pdf"), "Übung.pdf")

    def test_suffix_with_zero_body_budget_kept(self):
        out = safe_filename("stemislong." + "e" * 190)
        self.assertTrue(out.endswith("." + "e" * 190))
        self.assertEqual(len(out.encode("utf-8")), 200)

    def test_oversized_suffix_dropped(self):
        out = safe_filename("a." + "讲" * 70)
        self.assertNotIn("讲" * 70, out)
        self.assertRegex(out, r"~[0-9a-f]{8}$")

    def test_long_non_ascii_extension_kept(self):
        self.assertTrue(safe_filename("a" * 197 + ".讲义").endswith(".讲义"))
        self.assertEqual(safe_filename(". notes.pdf"), "notes.pdf")
        self.assertEqual(safe_filename("notes. ."), "notes")

    def test_separator_cannot_reappear(self):
        for n in ["a/../b.pdf", "x/\n/y.pdf", "|`weird`|.pdf"]:
            with self.subTest(n=n):
                out = safe_filename(n)
                self.assertNotIn("/", out)
                self.assertNotIn("\\", out)
                self.assertFalse(out.startswith("."))


if __name__ == "__main__":
    unittest.main()
