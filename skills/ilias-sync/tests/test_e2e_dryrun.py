"""Integration: sync dry-run, with a fake vault, a fake mirror and fake_pferd, all in temp dirs."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isync import paths
from tests.fixtures import ARCHIVE_DIR, REPORT_DIR, ALGO_TABLE, make_files, tree_hash
from tests.test_cli import entry
from tests.test_config import CFG_ROOT
from tests.test_runner import FAKE

if os.name == "nt":  # the fake PFERD and keyring helpers are executable shell/Python scripts with a shebang
    raise unittest.SkipTest("needs POSIX executables as test doubles")

BASE = "WS2026/algo/main"
KNOWN = [f"{BASE}/Folien/04_hashing.pdf", f"{BASE}/Folien/14_strings.pdf", f"{BASE}/Übungsblätter/blatt_13.pdf",
         f"{BASE}/Probeklausur/probe.pdf", f"{BASE}/Code/template.zip", f"{BASE}/Folien/01_intro.pdf"]


class E2EBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.vault, self.mirror = self.tmp / "vault", self.tmp / "mirror"
        root = paths.config_root(self.vault)
        (root / "courses").mkdir(parents=True)
        shutil.copy(CFG_ROOT / "settings.toml", root / "settings.toml")
        (root / "courses" / "WS2026.toml").write_text(ALGO_TABLE, encoding="utf-8")
        make_files(self.vault / "Courses/Algo", {"Vorlesung/04_hashing.pdf": "old hashing", "Vorlesung/01_intro.pdf": "intro",
                                                  "Vorlesung/.x.pdf.ilias-tmp": "leftover", "algo_complete.md": "# Algo"})
        make_files(self.mirror / "pferd", {f"{BASE}/Folien/04_hashing.pdf": "new hashing", f"{BASE}/Folien/14_strings.pdf": "s",
                                           f"{BASE}/Übungsblätter/blatt_13.pdf": "b", f"{BASE}/Probeklausur/probe.pdf": "p",
                                           f"{BASE}/Code/template.zip": "z", f"{BASE}/Folien/01_intro.pdf": "intro",
                                           f"{BASE}/Folien/old_removed.pdf": "gone"})
        os.chmod(self.mirror, 0o700)
        self.local = self.tmp / "local.toml"
        self.local.write_text(f'username = "uabcd"\nmirror_dir = "{self.mirror}"\npferd_bin = "{FAKE / "pferd"}"\n')
        report = {"found": [".", "Algorithmen I", "Algorithmen I/Folien"], "known": KNOWN,
                  "encountered_warnings": [], "encountered_errors": []}
        self.env = {"FAKE_PFERD_MODE": "ok", "FAKE_KEYRING": "present", "FAKE_PFERD_REPORT": json.dumps(report)}

    def sync(self, *argv, **env):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(entry.paths, "script_vault", return_value=self.vault), \
                mock.patch.object(paths, "LOCALCFG", self.local), mock.patch.dict(os.environ, {**self.env, **env}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(["sync", *argv])
        return code, out.getvalue(), err.getvalue()

    def report(self, out):
        rel = out.strip().splitlines()[-1].removeprefix("REPORT ")
        md = (self.vault / rel).read_text(encoding="utf-8")
        return md, json.loads((self.vault / rel).with_suffix(".json").read_text(encoding="utf-8"))



class E2E(E2EBase):
    def test_i1_first_dry_run_writes_only_reports(self):
        before = tree_hash(self.vault)
        code, out, err = self.sync()
        self.assertEqual(code, 0, err)
        self.assertEqual(tree_hash(self.vault, skip=REPORT_DIR), before)
        self.assertFalse((self.mirror / "state" / "state.json").exists())
        snap = json.loads((self.mirror / "state/known/WS2026__algo.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(snap["files"]), sorted(KNOWN))
        md, data = self.report(out)
        c = data["courses"][0]
        self.assertEqual((c["counts"]["new"], c["counts"]["updated"], c["counts"]["new_neu"], c["counts"]["identical"],
                          c["counts"]["skipped_ext"], c["remote_gone"]), (2, 1, 1, 1, 1, [f"{BASE}/Folien/old_removed.pdf"]))
        self.assertEqual(c["notes_status"]["state"], "no_manifest")
        self.assertIn("apply 后预计：新增待并入 2、更新待并入 1", md)
        self.assertIn("`Courses/Algo/Uebung/Original/blatt_13.pdf`（将会）", md)
        self.assertTrue(out.strip().splitlines()[-1].startswith("REPORT " + REPORT_DIR))

    def test_no_fetch_uses_snapshot_or_downgrades(self):
        code, out, _ = self.sync("--no-fetch")
        self.assertEqual(code, 0)
        c = self.report(out)[1]["courses"][0]
        self.assertEqual((c["known_snapshot"], c["items"]), (None, []))
        self.assertIn("远端清单快照", c["warnings"][0])
        self.sync()
        code, out, _ = self.sync("--no-fetch")
        c = self.report(out)[1]["courses"][0]
        self.assertEqual((c["downgraded_reason"], c["counts"]["updated"]), ("course_dry_run", 1))

    def test_i9_mirror_inside_vault(self):
        self.local.write_text(f'username = "u"\nmirror_dir = "{self.vault / "m"}"\npferd_bin = "{FAKE / "pferd"}"\n')
        before = tree_hash(self.vault)
        code, _, err = self.sync()
        self.assertEqual(code, 2)
        self.assertEqual(tree_hash(self.vault), before)

    def test_i10_fetch_failure(self):
        before = tree_hash(self.vault)
        code, out, err = self.sync(FAKE_PFERD_MODE="fail")
        self.assertEqual(code, 1)
        md, data = self.report(out)
        self.assertEqual((data["mode"], data["fetch"]["failure_kind"]), ("failed", "exit_nonzero"))
        self.assertIn("抓取失败（exit_nonzero）", md)
        self.assertEqual(tree_hash(self.vault, skip=REPORT_DIR), before)

    def test_i11_prompt_and_missing_password(self):
        for env, kind in [({"FAKE_PFERD_MODE": "prompt"}, "auth_prompt"), ({"FAKE_KEYRING": "absent"}, "auth_missing")]:
            with self.subTest(kind=kind):
                code, out, _ = self.sync(**env)
                self.assertEqual(code, 1)
                self.assertEqual(self.report(out)[1]["fetch"]["failure_kind"], kind)

    def test_unknown_key_and_empty_table(self):
        self.assertEqual(self.sync("nope")[0], 2)
        (paths.config_root(self.vault) / "courses/WS2026.toml").write_text('schema = 1\nsemester = "WS2026"\n')
        self.assertEqual(self.sync()[0], 2)


if __name__ == "__main__":
    unittest.main()
