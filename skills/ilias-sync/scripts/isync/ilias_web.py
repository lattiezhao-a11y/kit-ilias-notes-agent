"""Access ILIAS web pages with the session PFERD left after login: My Courses, semesters, adding to favorites (used only by the add command)."""
import html
import http.cookies
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from .i18n import L

BASE = "https://ilias.studium.kit.edu/"
MEMBERSHIPS = BASE + "ilias.php?baseClass=ilMembershipOverviewGUI"


class WebError(Exception):
    """ILIAS web access failed or the page structure is not as expected."""


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href") or "", []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((" ".join("".join(self._text).split()), html.unescape(self._href)))
            self._href = None


def cookie_header(mirror: Path) -> str:
    files = [p for p in (mirror / "discover" / ".cookies", mirror / "pferd" / ".cookies") if p.is_file()]
    if not files:
        raise WebError(L("没有 ILIAS 会话 cookie：先运行一次 discover", "No ILIAS session cookie: run discover once first"))
    jar = http.cookies.SimpleCookie()
    for line in max(files, key=lambda p: p.stat().st_mtime).read_text(encoding="utf-8").splitlines():
        if line.startswith("Set-Cookie:"):
            jar.load(line.split(":", 1)[1].strip())
    return "; ".join(f"{k}={m.value}" for k, m in jar.items() if m["path"] in ("/", ""))


def fetch(url: str, cookies: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"Cookie": cookies, "User-Agent": "ilias-sync"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8", "replace"), r.url
    except OSError as e:
        raise WebError(L(f"访问 ILIAS 失败：{url}：{e}", f"Accessing ILIAS failed: {url}: {e}")) from None


def links(page: str) -> list[tuple[str, str]]:
    p = _Links()
    p.feed(page)
    return p.links


def memberships(cookies: str) -> list[tuple[str, int]]:
    """Courses under \"Meine Kurse und Gruppen\": [(title, ref_id)], de-duplicated, in page order."""
    page, final = fetch(MEMBERSHIPS, cookies)
    if "ilMembershipOverviewGUI" not in final:
        raise WebError(L(f"会话已失效或页面被重定向：{final}", f"Session expired or page redirected: {final}"))
    out = []
    for text, href in links(page):
        m = re.search(r"goto\.php/crs/(\d+)|target=crs_(\d+)", href)
        if m and text and (text, int(m.group(1) or m.group(2))) not in out:
            out.append((text, int(m.group(1) or m.group(2))))
    return out


def course_page(ref_id: int, cookies: str) -> str:
    return fetch(f"{BASE}goto.php/crs/{ref_id}", cookies)[0]


def add_to_favorites(ref_id: int, page: str, cookies: str) -> bool:
    """Click the \"Zu Favoriten hinzufügen\" link for this course on its page; return False if the course is already a favorite (the page then has only a remove link)."""
    raw = [html.unescape(u) for u in re.findall(r"""ilias\.php\?[^"'<>\s]*cmd=(?:addToDesk|removeFromDesk)[^"'<>\s]*""", page)]
    hrefs = [h for _, h in links(page)] + raw  # new ILIAS puts the favorite action in button attributes, not <a href>
    for href in hrefs:
        if "cmd=addToDesk" in href and re.search(rf"item_ref_id={ref_id}(?!\d)", href) and "type=crs" in href:
            fetch(BASE + href.lstrip("/"), cookies)
            return True
    if any("cmd=removeFromDesk" in h and re.search(rf"item_ref_id={ref_id}(?!\d)", h) for h in hrefs):
        return False
    raise WebError(L(f"课程页上找不到加入收藏的链接（crs {ref_id}）", f"No add-to-favorites link found on the course page (crs {ref_id})"))
