"""state.py: empty state, round trip, atomic 600 write, corrupt file renamed and recovered."""
import datetime
import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isync import state
from tests.fs import POSIX_MODES


class State(unittest.TestCase):
    def setUp(self):
        self.m = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.m)

    def test_missing_is_empty(self):
        self.assertEqual(state.load(self.m), (state.empty(), None))

    def test_roundtrip_and_mode(self):
        s, _ = state.load(self.m)
        state.record_provenance(s, "algo", "Algo", "WS2026/algo/main/a.pdf", "aa", "Courses/Algo/Vorlesung/a.pdf",
                                "identical", "r1")
        state.record_delivered(s, "algo", "Algo", "bb", "Courses/Algo/_neu/b.pdf", "r1")
        state.save(self.m, s)
        p = state.state_path(self.m)
        if POSIX_MODES:
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        back, warn = state.load(self.m)
        self.assertIsNone(warn)
        c = back["courses"]["algo"]
        self.assertEqual(c["provenance"]["WS2026/algo/main/a.pdf"]["via"], "identical")
        self.assertEqual(c["delivered"]["bb"]["local_path"], "Courses/Algo/_neu/b.pdf")
        self.assertIsNotNone(back["updated_at"])
        self.assertEqual(sorted(os.listdir(p.parent)), ["state.json"])

    def test_unknown_via_rejected(self):
        with self.assertRaises(ValueError):
            state.record_provenance(state.empty(), "a", "A", "p", "s", "l", "copied", "r")

    def test_corrupt_files_are_renamed(self):
        good = {"schema": 1, "updated_at": None, "courses": {"a": {"local_folder": "A", "provenance": {},
                                                                    "delivered": {}}}}
        prov = {"sha256": "s", "local_path": "l", "via": "identical", "run_id": "r"}

        def course(**kw):
            return json.dumps({**good, "courses": {"a": {"local_folder": "A", "provenance": {}, "delivered": {},
                                                          **kw}}})
        bads = ["{", "[]", b"\xff\xfe{",
                json.dumps({**good, "schema": True}), json.dumps({k: v for k, v in good.items() if k != "updated_at"}),
                json.dumps({**good, "updated_at": 123}), json.dumps({**good, "updated_at": ""}),
                course(local_folder=None), course(local_folder=""), course(provenance={"p": {**prov, "via": "x"}}),
                course(provenance={"": prov}), course(provenance={"p": {**prov, "sha256": ""}}),
                course(delivered={"s": {"local_path": "l", "run_id": 1}}),
                course(delivered={"": {"local_path": "l", "run_id": "r"}}),
                json.dumps({**good, "courses": {"": good["courses"]["a"]}})]
        for i, bad in enumerate(bads):
            with self.subTest(i=i):
                p = state.state_path(self.m)
                p.parent.mkdir(exist_ok=True)
                p.write_bytes(bad if isinstance(bad, bytes) else bad.encode("utf-8"))
                raw = p.read_bytes()
                s, warn = state.load(self.m)
                self.assertEqual(s, state.empty())
                self.assertIn("已改名", warn)
                self.assertFalse(p.exists())
                kept = self.m / "state" / warn.split("已改名为 ")[1].split(" ")[0]
                self.assertEqual(kept.read_bytes(), raw)
        self.assertEqual(len([n for n in os.listdir(self.m / "state") if n.startswith("state.json.corrupt-")]),
                         len(bads))
        self.assertTrue(state.valid(json.loads(course(provenance={"p": prov}))))

    def test_corrupt_name_collision_never_overwrites(self):
        p = state.state_path(self.m)
        p.parent.mkdir()
        fixed = datetime.datetime(2026, 12, 3, 18, 0, 0, 1)
        with mock.patch.object(state.datetime, "datetime", wraps=datetime.datetime) as dt:
            dt.now.return_value = fixed
            for content in ["{1", "{2", "{3"]:
                p.write_text(content)
                state.load(self.m)
        names = sorted(n for n in os.listdir(p.parent) if n.startswith("state.json.corrupt-"))
        self.assertEqual(len(names), 3)
        self.assertEqual(sorted((p.parent / n).read_text(encoding="utf-8") for n in names), ["{1", "{2", "{3"])

    @unittest.skipUnless(POSIX_MODES, "chmod cannot make a folder unreadable on Windows")
    def test_os_errors_surface(self):
        p = state.state_path(self.m)
        p.parent.mkdir()
        p.write_text("{")
        os.chmod(p.parent, 0o500)
        self.addCleanup(os.chmod, p.parent, 0o700)
        with self.assertRaises(OSError):
            state.load(self.m)

    def test_valid_file_loaded(self):
        p = state.state_path(self.m)
        p.parent.mkdir()
        good = {"schema": 1, "updated_at": "t", "courses": {}}
        p.write_text(json.dumps(good))
        self.assertEqual(state.load(self.m), (good, None))


if __name__ == "__main__":
    unittest.main()
