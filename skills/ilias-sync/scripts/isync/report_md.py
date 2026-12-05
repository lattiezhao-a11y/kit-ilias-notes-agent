"""Markdown report: external strings are always escaped into inline code; paths that do not exist yet are not wikilinks."""
import re
import shutil
import subprocess
from pathlib import Path

from . import links
from .i18n import L
from .plan import CoursePlan, Entry
from .report_json import counts, projected

CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
REASONS = {"cli_dry_run": L("命令行 --dry-run", "command line --dry-run"),
           "course_dry_run": L("课程表 mode = dry-run", "course table mode = dry-run"),
           "fetch_failed": L("抓取失败", "fetch failed"),
           "no_known_snapshot": L("没有远端清单快照", "no remote listing snapshot"),
           "not_in_favorites": L("未在 Favoriten 中找到", "not found in Favoriten"),
           "local_folder_missing": L("本地课程目录不存在", "local course folder does not exist"),
           "layout_ambiguous": L("本地有仅大小写不同的目录", "local folders differ only by case"),
           "bulk_update_guard": L("批量更新保护", "bulk update guard")}
WARN_REASONS = ("fetch_failed", "no_known_snapshot", "not_in_favorites", "local_folder_missing", "layout_ambiguous",
                "bulk_update_guard")


def code(s: str) -> str:
    s = CONTROL_RE.sub(" ", s).replace("|", "\\|")
    run = max((len(m) for m in re.findall(r"`+", s)), default=0)
    fence = "`" * (run + 1)
    pad = " " if s.startswith("`") or s.endswith("`") or run else ""
    return f"{fence}{pad}{s}{pad}{fence}"


# Link style and the report's own folder (vault-relative), set by render() for the links in one report.
_STYLE = {"style": "obsidian", "base": ""}


def link(vault_rel: str) -> str:
    if re.search(r"[|\[\]#^]", vault_rel):
        return code(vault_rel)
    return links.link(_STYLE["style"], vault_rel, _STYLE["base"])


def git_tracked_pdf(vault: Path, vault_rel: str) -> bool:
    """True if the target PDF is not ignored by .gitignore (so obsidian-git would push it); False if git is unavailable."""
    git = shutil.which("git")
    if git is None or not (vault / ".git").exists():
        return False
    r = subprocess.run([git, "-C", str(vault), "check-ignore", "-q", vault_rel], capture_output=True)
    return r.returncode == 1


def _dest(cp: CoursePlan, e: Entry) -> str:
    p = f"Courses/{cp.course.local_folder}/{e.dest}"
    return link(p) if e.applied else code(p) + ("" if e.status == "error" else L("（将会）", " (planned)"))


def notes_line(cp: CoursePlan, notes: dict, dry: bool) -> str:
    st, name = notes["state"], notes.get("complete_md")
    if st == "no_complete_md":
        return L("该课没有 `_complete.md`", "This course has no `_complete.md`")
    if st == "no_folder":
        return L("本地课程目录不存在", "Local course folder does not exist")
    if st == "error":
        return L(f"无法判断（{code(notes.get('error') or '')}）", f"Cannot tell ({code(notes.get('error') or '')})")
    if st == "no_manifest":
        return L(f"{code(name)}：无 manifest，首次 apply 时按当时文件集建立基线（假设 A-09）",
                 f"{code(name)}: no manifest; the first apply will take the then-current file set as baseline")
    text = L(f"{code(name)}（baseline={notes['baseline']}）：新增未并入 {notes['new']}、已变 {notes['changed']}、"
             f"已删 {notes['removed']}、改名 {notes['renamed']}；_neu 待审 {notes['neu_pending']}",
             f"{code(name)} (baseline={notes['baseline']}): new, not merged {notes['new']}, changed {notes['changed']}, "
             f"removed {notes['removed']}, renamed {notes['renamed']}; _neu to review {notes['neu_pending']}")
    stale = notes["new"] + notes["changed"] + notes["removed"] + notes["renamed"]
    if not dry and stale:
        text += L(f"。需要时说「增量整合 {cp.course.local_folder}」",
                  f". If needed, say \"incremental consolidate {cp.course.local_folder}\"")
    return text


def _short_notes(notes: dict) -> str:
    st = notes["state"]
    if st == "ok":
        return L(f"待并入 {notes['new'] + notes['changed']}", f"to merge {notes['new'] + notes['changed']}")
    return {"no_complete_md": L("无 _complete.md", "no _complete.md"), "no_manifest": L("无 manifest", "no manifest"),
            "no_folder": L("无目录", "no folder")}.get(st, L("无法判断", "unknown"))


def summary_row(cp: CoursePlan, notes: dict) -> str:
    c = counts(cp)
    skipped = c["skipped_ext"] + c["ignored"] + c["dismissed"] + c["duplicate"]
    neu = c["new_neu"] + c["suspect_update"] + c["conflict_local_modified"]
    cells = [code(cp.course.local_folder), cp.effective_mode, c["new"], c["updated"], c["new_neu"], c["suspect_update"],
             c["conflict_local_modified"], c["local_modified"], skipped, c["error"], neu, _short_notes(notes)]
    return "| " + " | ".join(str(x) for x in cells) + " |"


def edition_text(ed: dict | None) -> str:
    if not ed:
        return L("未识别", "unknown")

    def fmt(d):
        return L("、", ", ").join(f"{k if k != 'unknown' else L('未识别', 'unknown')} ×{v}" for k, v in d.items()) or L("无", "none")
    unk = L("未识别", "unknown")
    head = L(f"本地 Vorlesung 首页：{fmt(ed['local'])}。ILIAS 讲义首页：{fmt(ed['remote'])}。"
             f"ILIAS 课程标题：{ed['title'] or unk}。",
             f"Local Vorlesung first page: {fmt(ed['local'])}. ILIAS lecture first page: {fmt(ed['remote'])}. "
             f"ILIAS course title: {ed['title'] or unk}.")
    if ed["switched"]:
        return head + L(" → **检测到换届**", " -> **new edition detected**")
    if ed["dominant_local"] is None or ed["dominant_remote"] is None:
        return head + L(" → 未识别，不判断是否换届", " -> unknown, no edition check")
    return head + L(" → 同一届，未换届", " -> same edition")


def switch_warning(cp: CoursePlan) -> str:
    ed = cp.edition
    head = L(f"> [!warning] {cp.course.local_folder}：检测到换届——ILIAS 是 **{ed['dominant_remote']}** 版，本地 Vorlesung 是 "
             f"**{ed['dominant_local']}** 版。",
             f"> [!warning] {cp.course.local_folder}: new edition detected. ILIAS has **{ed['dominant_remote']}**, "
             f"local Vorlesung has **{ed['dominant_local']}**. ")
    if cp.downgraded_reason == "bulk_update_guard":
        return head + L(f"以 ILIAS 新版为准；大量「更新」与批量更新保护都来自换届，确认后用 --confirm-bulk-update {cp.course.key} 执行。",
                        f"The newer ILIAS edition wins; the many \"updates\" and the bulk update guard come from the edition "
                        f"change. After checking, run with --confirm-bulk-update {cp.course.key}.")
    # Not blocked: the new term's files are being uploaded one by one and were imported normally;
    # older local lectures stay until ILIAS replaces them. Nothing to confirm.
    return head + L("新一届的文件正在陆续上传，本次已正常导入；本地旧届讲义保留到被新版替换为止，无需操作。",
                    "The new term's files are being uploaded one by one and were imported normally; older local "
                    "lectures stay until they are replaced. Nothing to do.")


def planned(e: Entry) -> str:
    return e.item.status if e.status == "error" else e.status


def _src(e: Entry) -> str:
    m = e.item.m
    return code(f"{m.source_dir}/{m.ilias_path}")


def _table(title: str, header: list[str], rows: list[list[str]]) -> list[str]:
    out = [L(f"### {title}（{len(rows)}）", f"### {title} ({len(rows)})")]
    if rows:
        out += ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
        out += ["| " + " | ".join(r) + " |" for r in rows]
    return out + [""]


def course_section(cp: CoursePlan, notes: dict, vault: Path, dry_run_report: bool) -> list[str]:
    key, folder, dry = cp.course.key, cp.course.local_folder, cp.effective_mode == "dry-run"
    out = [L(f"## {code(folder)}（`Courses/{folder}/`）· {cp.effective_mode}",
             f"## {code(folder)} (`Courses/{folder}/`) · {cp.effective_mode}"), ""]
    if cp.edition and cp.edition["switched"]:
        out += [switch_warning(cp), ""]
    if cp.downgraded_reason in WARN_REASONS:
        extra = (L("：", ": ") + ", ".join(map(code, cp.missing_sources))) if cp.missing_sources else ""
        out += [L(f"> [!warning] 本课只出报告（{REASONS[cp.downgraded_reason]}{extra}），没有复制任何文件。",
                  f"> [!warning] Report only for this course ({REASONS[cp.downgraded_reason]}{extra}); no files were copied."), ""]
    out += [f"> [!warning] {code(w)}" for w in cp.warnings] + ([""] if cp.warnings else [])
    out += [L("### 🔁 学期版本", "### 🔁 Semester edition"), edition_text(cp.edition), ""]
    es = cp.entries
    new = [e for e in es if planned(e) == "new" and e.category != "_neu"]
    out += _table(L("🆕 新增", "🆕 New"), [L("文件", "File"), L("ILIAS 位置", "ILIAS location"), L("去向", "Destination"), L("判定依据", "Reason")],
                  [[code(e.item.m.name), _src(e), _dest(cp, e), code(e.note or e.item.reason)] for e in new])
    upd = [e for e in es if planned(e) == "updated"]
    out += _table(L("♻️ 更新", "♻️ Updated"), [L("本地文件", "Local file"), L("ILIAS 文件", "ILIAS file"), L("匹配方式", "Matched by"),
                                     L("旧版备份", "Old version backup"), L("删除的 _txt", "Removed _txt"), L("文本层", "Text layer")],
                  [[link(f"Courses/{folder}/{e.dest}"), _src(e), code(e.item.kind or ""),
                    code(e.backup) if e.backup else (L("（将会备份）", "(will be backed up)") if dry else "—"),
                    L("、", ", ").join(map(code, e.txt_removed)) or "—",
                    {True: L("有变化", "changed"), False: L("无变化", "unchanged"), None: L("未知", "unknown")}[e.text_changed]] for e in upd])
    neu = [e for e in es if planned(e) == "new" and e.category == "_neu"]
    out += _table(L("📥 进入 `_neu/` 待你确认", "📥 Moved to `_neu/` for your review"),
                  [L("文件", "File"), L("ILIAS 位置", "ILIAS location"), L("去向", "Destination"), L("原因", "Reason")],
                  [[code(e.item.m.name), _src(e), _dest(cp, e), code(e.note or e.item.reason)] for e in neu])
    sus = [e for e in es if planned(e) in ("suspect_update", "conflict_local_modified")]
    out += _table(L("❓ 疑似更新 / ⚠️ 冲突", "❓ Suspected update / ⚠️ Conflict"),
                  [L("ILIAS 文件", "ILIAS file"), L("疑似对应的本地文件", "Probable local file"), L("去向", "Destination"), L("原因", "Reason")],
                  [[_src(e), L("、", ", ").join(link(f"Courses/{folder}/{c.rel_path}") for c in e.item.candidates)
                    or (link(f"Courses/{folder}/{e.item.target.rel_path}") if e.item.target else "—"),
                    _dest(cp, e), code(e.item.reason)] for e in sus])
    errs = [e for e in es if e.status == "error"]
    if errs:
        out += _table(L("❌ 错误", "❌ Errors"), [L("ILIAS 文件", "ILIAS file"), L("计划动作", "Planned action"), L("错误", "Error")],
                      [[_src(e), e.item.status, code(e.error or "")] for e in errs])
    skip = [e for e in es if planned(e) in ("skipped_ext", "ignored", "dismissed", "duplicate", "local_modified")]
    out += [L(f"### ⏭️ 未导入 / 本地已改（{len(skip)}）", f"### ⏭️ Not imported / locally modified ({len(skip)})")]
    if skip:
        out.append(L("> [!note]- 展开", "> [!note]- Expand"))
        out += [L(f"> - {planned(e)}：{_src(e)}（{code(e.note if planned(e) != e.item.status else e.item.reason)}）",
                  f"> - {planned(e)}: {_src(e)} ({code(e.note if planned(e) != e.item.status else e.item.reason)})") for e in skip]
    tracked = [e for e in new if git_tracked_pdf(vault, f"Courses/{folder}/{e.dest}")]
    if tracked:
        out += ["", L(f"> [!warning] 有 {len(tracked)} 个新 PDF 的目标目录不受 .gitignore 的 `*.pdf` 约束，会被 git 推送。",
                      f"> [!warning] {len(tracked)} new PDF(s) go to folders not covered by the `*.pdf` rule in .gitignore and would be pushed by git.")]
    out.append("")
    gone = cp.remote_gone
    out += [L(f"### 🔍 ILIAS 上本次未见（{'无法判定' if gone is None else len(gone)}）",
              f"### 🔍 Not seen on ILIAS this run ({'unknown' if gone is None else len(gone)})")]
    if gone is None:
        out.append(L("本次没有完整的远端清单（抓取有警告或没有快照），无法判定。",
                     "No complete remote listing this run (fetch had warnings or there is no snapshot), so this cannot be determined."))
    out += [f"- {code(g)}" for g in gone or []] + [""]
    out += [L("### 📝 笔记状态", "### 📝 Notes status"), notes_line(cp, notes, dry_run_report)]
    if dry:
        p = projected(cp)
        out.append(L(f"apply 后预计：新增待并入 {p['new']}、更新待并入 {p['changed']}（预计值，本次未复制任何文件）。",
                     f"Expected after apply: new to merge {p['new']}, updated to merge {p['changed']} (estimate; no files were copied this run)."))
    return out + [""]


def render(run: dict, plans: list[CoursePlan], notes: dict[str, dict], vault: Path,
           style: str = "obsidian", base: str = "") -> str:
    """style: "obsidian" or "markdown"; base: the report's folder relative to the vault (for relative links)."""
    _STYLE.update(style=style, base=base)
    mode = run["mode"]
    fetch = run["fetch"]
    out = ["---", "type: ilias-sync-report", f"run_id: {run['run_id']}", f"mode: {mode}",
           f"semester: {run['semester']}", f"courses: [{', '.join(cp.course.key for cp in plans)}]",
           f"fetch: {'ok' if fetch['ok'] else ('skipped' if not fetch['ran'] else 'failed')}", "---", "",
           L(f"# ILIAS 同步清单 · {run['run_id']} · {mode}", f"# ILIAS sync list · {run['run_id']} · {mode}"), ""]
    if mode != "apply":
        out += [L("> [!warning] 未向 vault 复制任何文件，以下均为「将会」发生的动作。",
                  "> [!warning] No files were copied to the vault; everything below is what would happen."), ""]
    if fetch["ran"] and not fetch["ok"]:
        out += [L(f"> [!danger] 抓取失败（{fetch['failure_kind']}）：{code(fetch.get('detail') or '')}。以下基于上次镜像。",
                  f"> [!danger] Fetch failed ({fetch['failure_kind']}): {code(fetch.get('detail') or '')}. Below is based on the previous mirror."), ""]
    out += [L("## 摘要", "## Summary"), "",
            L("| 课程 | 模式 | 新增 | 更新 | 新增→_neu | 疑似更新 | 冲突 | 本地已改 | 未导入 | 错误 | 进 _neu 合计 | 笔记状态 |",
              "| Course | Mode | New | Updated | New→_neu | Suspected update | Conflict | Locally modified | Not imported | Errors | Total to _neu | Notes status |"),
            "| " + " | ".join("---" for _ in range(12)) + " |"]
    out += [summary_row(cp, notes[cp.course.key]) for cp in plans] + [""]
    out += [switch_warning(cp) for cp in plans if cp.edition and cp.edition["switched"]]
    for cp in plans:
        out += course_section(cp, notes[cp.course.key], vault, mode != "apply")
    out += [L("## 运行信息", "## Run info"),
            L(f"- PFERD {fetch.get('pferd_version') or '—'}，exit {fetch.get('exit_code')}，"
              f"警告 {fetch.get('warnings', 0)}，错误 {fetch.get('errors', 0)}",
              f"- PFERD {fetch.get('pferd_version') or '—'}, exit {fetch.get('exit_code')}, "
              f"warnings {fetch.get('warnings', 0)}, errors {fetch.get('errors', 0)}")]
    out += [f"- {code(w)}" for w in run.get("warnings", [])]
    out.append(L(f"- 机器可读版本：`{run['run_id']}_{mode}.json`", f"- Machine-readable version: `{run['run_id']}_{mode}.json`"))
    return "\n".join(out) + "\n"
