"""portable.py (locks, PDF text with pdftotext or pypdf) and the MinerU-less fallback of pdf_to_md.py."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pdf_to_md as pm
import portable
from tests.pdfgen import write_pdf


class Locks(unittest.TestCase):
    def test_is_locked(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        p = d / "x.lock"
        self.assertFalse(portable.is_locked(p))
        with open(p, "a+") as fh:
            self.assertTrue(portable.lock(fh, blocking=False))
            self.assertTrue(portable.is_locked(p))
            portable.unlock(fh)
        self.assertFalse(portable.is_locked(p))


class PdfText(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        self.pdf = write_pdf(self.d / "a.pdf", ["Hello one", "Hello two", "Hello three"])

    def check(self):
        pages = portable.pdf_pages(self.pdf)
        self.assertEqual(len(pages), 3)
        self.assertIn("Hello two", pages[1])
        self.assertEqual(len(portable.pdf_pages(self.pdf, 2, 3)), 2)
        self.assertIsNone(portable.pdf_pages(self.d / "missing.pdf"))

    def test_pdftotext(self):
        if not shutil.which("pdftotext"):
            self.skipTest("pdftotext not installed")
        self.check()
        self.assertEqual(portable.pdf_page_count(self.pdf), 3)

    def test_pypdf(self):
        if portable._pypdf() is None:
            self.skipTest("pypdf not available")
        with mock.patch.object(portable.shutil, "which", return_value=None):
            self.check()
            self.assertEqual(portable.pdf_page_count(self.pdf), 3)
            self.assertEqual(portable.pdf_backend(), "pypdf")


class Fallback(unittest.TestCase):
    def setUp(self):
        if portable.pdf_backend() is None:
            self.skipTest("no PDF text backend")
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d)
        write_pdf(self.d / "Kurs/Vorlesung/VL01.pdf", ["Satz eins", "Satz zwei"])
        env = {"MINERU_BIN": str(self.d / "no-mineru"), "PDF_TO_MD_LOCK": str(self.d / "lock"),
               "PDF_TO_MD_RUNNING": str(self.d / "running")}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(setattr, pm, "USE_FALLBACK", False)

    def test_text_fallback_then_upgrade(self):
        self.assertEqual(pm.main([str(self.d / "Kurs")]), 0)
        md = self.d / "Kurs/Vorlesung/_md/VL01.md"
        text = md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(pm.FALLBACK_MARK))
        self.assertIn("<!-- page 2 of 2 -->", text)
        self.assertIn("Satz zwei", text)
        self.assertFalse(pm.conversion_running())
        pm.USE_FALLBACK = False
        # once MinerU is installed, the fallback file counts as outdated
        with mock.patch.object(pm, "mineru_available", return_value=True):
            self.assertEqual(pm._process("Vorlesung/VL01.pdf", self.d / "Kurs/Vorlesung/VL01.pdf", md,
                                         False, True, 10), "STALE")


if __name__ == "__main__":
    unittest.main()
