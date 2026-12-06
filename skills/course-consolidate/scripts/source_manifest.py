#!/usr/bin/env python3
"""Source-manifest command line: records which original PDFs a _complete.md is based on.

Usage:
    python3 source_manifest.py init   <course dir> [--complete <file name>] [--dirs JSON]
    python3 source_manifest.py status <course dir> [--complete <file name>] [--dirs JSON] [--json]
    python3 source_manifest.py record <course dir> --files <relative path...> [--sections <heading...>] [--mode full|incremental]
    python3 source_manifest.py exclude <course dir> --file <relative path> --reason <text>
    python3 source_manifest.py resolve <course dir> [--prune-removed] [--apply-renames] [--dry-run]
    python3 source_manifest.py find-old <course dir> <relative path> [--archive <archive dir>]
(all of them accept --complete and --dirs)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import manifest_lib as ml  # noqa: E402
from i18n import L  # noqa: E402


def _context(args) -> tuple[Path, str | None, dict | None]:
    root = Path(args.course).resolve()
    if not root.is_dir():
        raise ml.ManifestError(L(f"课程目录不存在：{root}", f"course directory does not exist: {root}"))
    dirs = None
    if args.dirs is not None:
        try:
            dirs = ml.validate_dirs(json.loads(args.dirs))
        except json.JSONDecodeError as e:
            raise ml.ManifestError(L(f"--dirs 不是合法 JSON：{e}", f"--dirs is not valid JSON: {e}")) from None
    return root, ml.find_complete(root, args.complete), dirs


def cmd_init(args) -> int:
    root, cmd, dirs = _context(args)
    if cmd is None:
        raise ml.ManifestError(L(f"{root} 没有 _complete.md，无需 manifest", f"{root} has no _complete.md, so no manifest is needed"))
    path = ml.manifest_path(root, cmd)
    if path.exists():
        raise ml.ManifestError(L(f"manifest 已存在，拒绝覆盖：{path}", f"manifest already exists, refusing to overwrite: {path}"))
    m = ml.bootstrap(cmd, ml.scan(root, dirs))
    ml.save(path, m)
    print(L(f"已建立 bootstrap 基线：{path.name}（{len(m['sources'])} 个 PDF）",
            f"Bootstrap baseline created: {path.name} ({len(m['sources'])} PDFs)"))
    return 0


def cmd_status(args) -> int:
    root, cmd, dirs = _context(args)
    if cmd is None:
        out = {"state": "no_complete_md", "complete_md": None, "manifest": None}
    else:
        m = ml.load(ml.manifest_path(root, cmd))
        if m is None:
            out = {"state": "no_manifest", "complete_md": cmd, "manifest": None}
        else:
            out = {"state": "ok", "complete_md": cmd, "manifest": ml.manifest_path(root, cmd).name,
                   "baseline": m.get("baseline"), **ml.status(root, m, ml.scan(root, dirs))}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif out["state"] != "ok":
        print({"no_complete_md": L("该课没有 _complete.md", "this course has no _complete.md"),
               "no_manifest": L("无 manifest，无法判断", "no manifest, cannot tell")}[out["state"]])
    else:
        print(L(f"{cmd}（baseline={out['baseline']}）：新增 {len(out['new'])}，已变 {len(out['changed'])}，"
                f"已删 {len(out['removed'])}，改名 {len(out['renamed'])}，未变 {out['unchanged']}，"
                f"不纳入 {out['excluded']}，_neu 待审 {out['neu_pending']}",
                f"{cmd} (baseline={out['baseline']}): new {len(out['new'])}, changed {len(out['changed'])}, "
                f"removed {len(out['removed'])}, renamed {len(out['renamed'])}, unchanged {out['unchanged']}, "
                f"excluded {out['excluded']}, _neu pending review {out['neu_pending']}"))
        for k in ("new", "removed"):
            for p in out[k]:
                print(f"  {k}: {p}")
        for c in out["changed"]:
            print(f"  changed: {c['path']}")
        for r in out["renamed"]:
            print(f"  renamed: {r['from']} → {r['to']}")
    return 0


def _loaded(args) -> tuple[Path, Path, dict, dict | None]:
    root, cmd, dirs = _context(args)
    if cmd is None:
        raise ml.ManifestError(L(f"{root} 没有 _complete.md", f"{root} has no _complete.md"))
    path = ml.manifest_path(root, cmd)
    m = ml.load(path)
    if m is None:
        raise ml.ManifestError(L(f"{path.name} 不存在，先运行 init 建立基线", f"{path.name} does not exist; run init first to create the baseline"))
    return root, path, m, dirs


def cmd_record(args) -> int:
    root, path, m, dirs = _loaded(args)
    ml.record(m, ml.scan(root, dirs), args.files, args.sections, args.mode)
    ml.save(path, m)
    print(L(f"已登记 {len(args.files)} 个文件（baseline=consolidate）", f"Recorded {len(args.files)} files (baseline=consolidate)"))
    return 0


def cmd_exclude(args) -> int:
    root, path, m, dirs = _loaded(args)
    ml.exclude(m, ml.scan(root, dirs), args.file, args.reason)
    ml.save(path, m)
    print(L(f"已标记不纳入：{args.file}", f"Marked as excluded: {args.file}"))
    return 0


def cmd_resolve(args) -> int:
    if not (args.prune_removed or args.apply_renames):
        raise ml.ManifestError(L("resolve 需要 --prune-removed 和/或 --apply-renames", "resolve needs --prune-removed and/or --apply-renames"))
    root, path, m, dirs = _loaded(args)
    current = ml.scan(root, dirs)
    done = ml.resolve(m, ml.status(root, m, current), current, args.prune_removed, args.apply_renames)
    if not args.dry_run and done:
        ml.save(path, m)
    for line in done or [L("无需处理", "nothing to do")]:
        print((L("（预览）", "(preview) ") if args.dry_run else "") + line)
    return 0


def cmd_find_old(args) -> int:
    root, _, m, _ = _loaded(args)
    archive = Path(args.archive) if args.archive else root.parent.parent / L("ForAgent/归档/ilias_旧版", "ilias-sync/archive") / root.name
    for p in ml.find_old(m, args.path, archive):
        print(p.as_posix())
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=L("管理 _complete.md 的 source manifest", "Manage the source manifest of a _complete.md"))
    sub = p.add_subparsers(dest="cmd", required=True)
    sps = {}
    for name in ("init", "status", "record", "exclude", "resolve", "find-old"):
        sp = sps[name] = sub.add_parser(name)
        sp.add_argument("course", help=L("课程目录，如 Courses/Algo", "course directory, e.g. Courses/Algo"))
        sp.add_argument("--complete", help=L("课程根目录下的 _complete.md 文件名（多份时必填）", "name of the _complete.md in the course root (required if there are several)"))
        sp.add_argument("--dirs", help=L('非标准布局，如 {"Vorlesung": "vorlesung", "extra": {"tutor": "Uebung"}}',
                                    'non-standard layout, e.g. {"Vorlesung": "vorlesung", "extra": {"tutor": "Uebung"}}'))
    sps["status"].add_argument("--json", action="store_true")
    sps["record"].add_argument("--files", nargs="+", required=True)
    sps["record"].add_argument("--sections", nargs="*")
    sps["record"].add_argument("--mode", choices=("full", "incremental"), default="incremental")
    sps["exclude"].add_argument("--file", required=True)
    sps["exclude"].add_argument("--reason", required=True)
    sps["resolve"].add_argument("--prune-removed", action="store_true")
    sps["resolve"].add_argument("--apply-renames", action="store_true")
    sps["resolve"].add_argument("--dry-run", action="store_true")
    sps["find-old"].add_argument("path", help=L("manifest 里登记的相对路径", "relative path recorded in the manifest"))
    sps["find-old"].add_argument("--archive", help=L("归档目录，默认 <vault>/ForAgent/归档/ilias_旧版/<课程目录名>", "archive directory, default <vault>/ilias-sync/archive/<course dir name>"))
    return p


COMMANDS = {"init": cmd_init, "status": cmd_status, "record": cmd_record, "exclude": cmd_exclude,
            "resolve": cmd_resolve, "find-old": cmd_find_old}


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.cmd](args)
    except ml.ManifestError as e:
        print(L(f"错误：{e}", f"Error: {e}"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
