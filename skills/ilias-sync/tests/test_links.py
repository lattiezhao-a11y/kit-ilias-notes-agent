"""links: Obsidian wikilinks vs. standard Markdown links relative to the containing file."""
import unittest

from isync import links


class Links(unittest.TestCase):
    def test_obsidian(self):
        self.assertEqual(links.link("obsidian", "Courses/Algo/algo_complete.md"), "[[Courses/Algo/algo_complete]]")
        self.assertEqual(links.link("obsidian", "Courses/Algo/V/01.pdf", text="VL 1"), "[[Courses/Algo/V/01.pdf|VL 1]]")

    def test_markdown_relative_and_encoded(self):
        self.assertEqual(links.link("markdown", "Courses/Digital technic/Vorlesung/01 (neu).pdf", "reports"),
                         "[Courses/Digital technic/Vorlesung/01 (neu).pdf](../Courses/Digital%20technic/Vorlesung/01%20%28neu%29.pdf)")
        self.assertEqual(links.link("markdown", "Courses/Algo/Übung.pdf", "Courses/Algo", "Ü"), "[Ü](Übung.pdf)")

    def test_slug_like_github(self):
        self.assertEqual(links.slug("3.2 Hash-Tabellen (offen)"), "32-hash-tabellen-offen")
        self.assertEqual(links.slug("2.1 哈希表：冲突"), "21-哈希表冲突")


if __name__ == "__main__":
    unittest.main()
