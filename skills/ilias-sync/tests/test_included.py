"""Do not import the question sheet when it is already contained in the Loesung: pairing rule, containment-ratio threshold, no-op when pdftotext is missing."""
import unittest
from pathlib import Path
from unittest import mock

from isync import included
from isync.match import Item
from isync.plan import Entry
from tests.test_match_early import M


def E(name):
    return Entry(Item(M(f"Übung/{name}", name), "new"), "Uebung", f"Uebung/Original/{name}")


class Included(unittest.TestCase):
    def test_partner_rules(self):
        es = [E("blatt_01.pdf"), E("blatt_01_loesung.pdf"), E("blatt_02.pdf"), E("Blatt 03 Solution.pdf"), E("Blatt 03.pdf")]
        self.assertEqual(included.solution_partner(es[0], es).item.m.name, "blatt_01_loesung.pdf")
        self.assertIsNone(included.solution_partner(es[1], es))
        self.assertIsNone(included.solution_partner(es[2], es))
        self.assertEqual(included.solution_partner(es[4], es).item.m.name, "Blatt 03 Solution.pdf")

    def test_drop_when_contained(self):
        es = [E("blatt_01.pdf"), E("blatt_01_loesung.pdf"), E("blatt_02.pdf"), E("blatt_02_loesung.pdf")]
        texts = {"blatt_01.pdf": ["A1", "B", "C"], "blatt_01_loesung.pdf": ["A1", "B", "C", "Lösung"],
                 "blatt_02.pdf": ["X", "Y", "Z"], "blatt_02_loesung.pdf": ["X", "Q"]}
        with mock.patch.object(included, "_lines", side_effect=lambda p: texts[Path(p).name]):
            included.drop_contained_tasks(es, Path("/m"))
        self.assertEqual([e.status for e in es], ["ignored", "new", "new", "new"])
        self.assertIsNone(es[0].dest)
        self.assertIn("blatt_01_loesung.pdf", es[0].note)

    def test_no_pdftotext_keeps_everything(self):
        es = [E("blatt_01.pdf"), E("blatt_01_loesung.pdf")]
        with mock.patch.object(included.portable, "pdf_pages", return_value=None):
            included.drop_contained_tasks(es, Path("/m"))
        self.assertEqual(es[0].status, "new")


if __name__ == "__main__":
    unittest.main()
