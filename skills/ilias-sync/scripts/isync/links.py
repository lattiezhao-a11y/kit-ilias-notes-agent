"""Write links in the configured style: Obsidian wikilinks or standard Markdown links.

Standard Markdown links are relative to the folder of the file that contains them, so they work on
GitHub, in VS Code, Typora and in Obsidian (file links; heading anchors follow GitHub's rules).
"""
import os
import re
from urllib.parse import quote

# Characters that need percent-encoding in a Markdown link destination; letters of any script stay readable.
_UNSAFE = re.compile(r"[\s()<>\[\]%#?\"'`|\\]")


def encode_path(path: str) -> str:
    return _UNSAFE.sub(lambda m: quote(m.group(0)), path)


def slug(heading: str) -> str:
    """GitHub's heading anchor: lowercase, drop punctuation except - and _, spaces become -."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def link(style: str, vault_rel: str, from_dir: str = "", text: str | None = None) -> str:
    """Link to a vault-relative path from a file in the vault-relative folder from_dir.

    obsidian: [[path]] (a .md target is written without its extension, as Obsidian does).
    markdown: [text](relative/path), text defaults to the vault-relative path.
    """
    if style == "obsidian":
        target = vault_rel[:-3] if vault_rel.endswith(".md") else vault_rel
        return f"[[{target}|{text}]]" if text else f"[[{target}]]"
    rel = os.path.relpath(vault_rel, from_dir or ".").replace(os.sep, "/")
    label = (text or vault_rel).replace("[", "\\[").replace("]", "\\]")
    return f"[{label}]({encode_path(rel)})"
