"""report_md: escaping, dry-run wording and warnings, zero-entry sections, MD and JSON counts agree, edition-change hint, note status."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from isync import report_md as rm
from isync.match import Item
from isync.plan import CoursePlan, Entry
from isync.report_json import counts
from tests.fixtures import course
from tests.test_match_early import L, M

FETCH = {"ran": True, "ok": True, "exit_code": 0, "pferd_version": "3.10.1", "warnings": 0, "errors": 0,
         "failure_kind": None}
RUN = {"run_id": "2026-12-03_180150", "mode": "dry-run", "semester": "WS2026", "fetch": FETCH}
NOTES = {"state": "no_manifest", "complete_md": "algo_complete.md"}


def cp(entries, mode="dry-run", reason="course_dry_run", edition=None, gone=()):
    return CoursePlan(course(), None, entries=entries, effective_mode=mode, downgraded_reason=reason,
                      remote_gone=list(gone), edition=edition)


def sample():
    t = L("Vorlesung/04_hashing.pdf", "old")
    return [Entry(Item(M("Folien/14_strings.pdf", "a"), "new"), "Vorlesung", "Vorlesung/14_strings.pdf", "文件夹名「Folien」"),
            Entry(Item(M("Folien/04_hashing.pdf", "b"), "updated", kind="name_exact", target=t), "Vorlesung",
                  "Vorlesung/04_hashing.pdf"),
            Entry(Item(M("Probeklausur/probe.pdf", "c"), "new"), "_neu", "_neu/probe.pdf", "考试类"),
            Entry(Item(M("Code/template.zip", "d"), "skipped_ext", reason="非 PDF"))]


class Render(unittest.TestCase):
    def setUp(self):
        self.vault = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.vault)

    def render(self, plans, run=RUN, notes=None):
        return rm.render(run, plans, {p.course.key: notes or NOTES for p in plans}, self.vault)

    def test_dry_run_wording_and_links(self):
        md = self.render([cp(sample())])
        self.assertIn("未向 vault 复制任何文件", md)
        self.assertIn("`Courses/Algo/Vorlesung/14_strings.pdf`（将会）", md)
        self.assertNotIn("[[Courses/Algo/Vorlesung/14_strings.pdf]]", md)
        self.assertIn("[[Courses/Algo/Vorlesung/04_hashing.pdf]]", md)
        self.assertIn("### 🔍 ILIAS 上本次未见（0）", md)
        self.assertIn("### ❓ 疑似更新 / ⚠️ 冲突（0）", md)
        self.assertIn("无 manifest，首次 apply 时按当时文件集建立基线", md)
        self.assertIn("apply 后预计：新增待并入 1、更新待并入 1", md)
        self.assertNotIn("增量整合", md)

    def test_summary_matches_counts(self):
        p = cp(sample())
        md = self.render([p])
        row = next(l for l in md.splitlines() if l.startswith("| `Algo`"))
        cells = [c.strip() for c in row.strip("|").split("|")]
        c = counts(p)
        self.assertEqual(cells[2:11], [str(x) for x in (c["new"], c["updated"], c["new_neu"], c["suspect_update"],
                                                         c["conflict_local_modified"], c["local_modified"],
                                                         c["skipped_ext"] + c["ignored"] + c["dismissed"] + c["duplicate"],
                                                         c["error"], c["new_neu"] + c["suspect_update"]
                                                         + c["conflict_local_modified"])])

    def test_escaping_external_names(self):
        evil = "a|b`c\nd[[x]].pdf"
        e = Entry(Item(M(f"F/{evil}", "z"), "new"), "Vorlesung", "Vorlesung/safe.pdf", "")
        md = self.render([cp([e])])
        line = next(l for l in md.splitlines() if "safe.pdf" in l and l.startswith("| "))
        self.assertEqual(line.count(" | "), 3)
        self.assertNotIn("\nd[[x]]", md)
        self.assertEqual(rm.code("a`b"), "`` a`b ``")
        self.assertEqual(rm.code("x|y"), "`x\\|y`")

    def test_applied_uses_links_and_incremental_hint(self):
        es = sample()
        for e in es:
            e.applied = e.dest is not None
        notes = {"state": "ok", "complete_md": "algo_complete.md", "baseline": "bootstrap", "new": 1, "changed": 1,
                 "removed": 0, "renamed": 0, "neu_pending": 1}
        md = self.render([cp(es, mode="apply", reason=None)], run={**RUN, "mode": "apply"}, notes=notes)
        self.assertIn("[[Courses/Algo/Vorlesung/14_strings.pdf]]", md)
        self.assertNotIn("未向 vault 复制任何文件", md)
        self.assertIn("需要时说「增量整合 Algo」", md)
        # Standard Markdown: the same link, relative to the report's folder.
        std = rm.render({**RUN, "mode": "apply"}, [cp(es, mode="apply", reason=None)], {"algo": notes}, self.vault,
                        "markdown", "reports")
        self.assertIn("[Courses/Algo/Vorlesung/14_strings.pdf](../Courses/Algo/Vorlesung/14_strings.pdf)", std)
        rm.render(RUN, [], {}, self.vault)  # reset the module's link style for the other tests

    def test_warnings_edition_and_failure(self):
        ed = {"local": {"SS2025": 13}, "remote": {"WS2026": 10}, "title": None, "dominant_local": "SS2025",
              "dominant_remote": "WS2026", "switched": True}
        p = cp(sample(), reason="bulk_update_guard", edition=ed)
        run = {**RUN, "fetch": {**FETCH, "ok": False, "failure_kind": "auth_missing", "detail": "请 login"}}
        md = self.render([p], run=run)
        self.assertEqual(md.count("检测到换届——"), 2)
        self.assertIn("批量更新保护", md)
        self.assertIn("--confirm-bulk-update algo", md)
        self.assertIn("抓取失败（auth_missing）", md)
        # New edition but not blocked (files arrive week by week): informational, nothing to confirm.
        ok = self.render([cp(sample(), mode="apply", reason=None, edition=ed)], run={**RUN, "mode": "apply"})
        self.assertIn("检测到换届——", ok)
        self.assertIn("无需操作", ok)
        self.assertNotIn("--confirm-bulk-update", ok)
        p2 = cp([], reason="not_in_favorites")
        p2.missing_sources = ["tut"]
        p2.remote_gone = None
        md = self.render([p2])
        self.assertIn("未在 Favoriten 中找到：`tut`", md)
        self.assertIn("无法判定", md)

    def test_notes_variants(self):
        for st, want in [({"state": "no_complete_md"}, "没有 `_complete.md`"), ({"state": "error", "error": "x"}, "无法判断")]:
            self.assertIn(want, rm.notes_line(cp([]), st, True))

    @unittest.skipUnless(shutil.which("git"), "需要 git")
    def test_e20_git_hint(self):
        subprocess.run(["git", "init", "-q", str(self.vault)], check=True)
        (self.vault / ".gitignore").write_text("*.pdf\n!Courses/Algo/Vorlesung/*.pdf\n")
        md = self.render([cp(sample())])
        self.assertIn("会被 git 推送", md)
        (self.vault / ".gitignore").write_text("*.pdf\n")
        self.assertNotIn("会被 git 推送", self.render([cp(sample())]))


if __name__ == "__main__":
    unittest.main()
