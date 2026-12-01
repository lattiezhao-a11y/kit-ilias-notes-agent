"""Matching steps 4-7 and the full match(): already delivered, equal normalized name, fuzzy similarity, new."""
from collections.abc import Callable

from .i18n import L
from .config import Course, setting_num
from .match import Item, match_early
from .names import fuzzy_similar, name_key
from .scan import LFile, MFile


def match_late(rest: list[MFile], ls: list[LFile], all_mirror_shas: set[str], claimed: set[str],
               delivered: dict, mcat: Callable[[MFile], str], threshold: float, reimport: bool) -> list[Item]:
    items, left = [], []
    for m in rest:
        if m.sha256 in delivered and not reimport:
            items.append(Item(m, "dismissed", reason=L("曾由本工具交付、之后被删除", "Delivered by this tool earlier, then deleted")))
        else:
            left.append(m)
    pool = [lf for lf in sorted(ls, key=lambda x: x.rel_path)
            if lf.ext == ".pdf" and lf.sha256 not in all_mirror_shas and lf.rel_path not in claimed]
    mgroups, lgroups = {}, {}
    for m in left:
        mgroups.setdefault(name_key(m.name), []).append(m)
    for lf in pool:
        lgroups.setdefault(name_key(lf.name), []).append(lf)
    decided = set()
    for k in sorted(mgroups):
        ms = mgroups[k]
        cands = [lf for lf in lgroups.get(k, []) if lf.rel_path not in claimed] if k else []
        if not cands:
            continue
        if len(ms) == 1:
            m = ms[0]
            pick = cands if len(cands) == 1 else [lf for lf in cands if lf.category == mcat(m)]
            if len(pick) == 1:
                claimed.add(pick[0].rel_path)
                items.append(Item(m, "updated", kind="name_exact", target=pick[0], reason=L("规范化文件名相等且唯一", "Normalized file names are equal and unique")))
            else:
                items.append(Item(m, "suspect_update", kind="name_exact", candidates=cands,
                                  reason=L("规范化文件名相等但有多个本地候选", "Normalized file names are equal but there are several local candidates")))
        else:
            items += [Item(m, "suspect_update", kind="name_exact", candidates=cands,
                           reason=L("多个 ILIAS 文件规范化名相同", "Several ILIAS files have the same normalized name")) for m in ms]
        decided.update(m.mirror_path for m in ms)
    for m in left:
        if m.mirror_path in decided:
            continue
        k = name_key(m.name)
        cands = [lf for lf in pool if lf.rel_path not in claimed and fuzzy_similar(k, name_key(lf.name), threshold)]
        if cands:
            items.append(Item(m, "suspect_update", kind="name_fuzzy", candidates=cands, reason=L("文件名相似", "File names are similar")))
        else:
            items.append(Item(m, "new", reason=L("本地没有对应文件", "No matching local file")))
    return items


def match(ms: list[MFile], ls: list[LFile], archive: set[str], state: dict, course: Course, settings: dict,
          mcat: Callable[[MFile], str], local_prefix: str, reimport_dismissed: bool = False) -> list[Item]:
    """Full match for one course: exactly one Item per mirror file, sorted by mirror_path. Pure function, writes no state."""
    threshold = setting_num(settings, "match", "fuzzy_threshold", 0.5, 1.0)
    early = match_early(ms, ls, archive, state, course, settings, mcat, local_prefix, reimport_dismissed)
    late = match_late(early.rest, ls, {m.sha256 for m in ms}, early.claimed, state.get("delivered", {}), mcat,
                      threshold, reimport_dismissed)
    return sorted(early.items + late, key=lambda i: i.m.mirror_path)
