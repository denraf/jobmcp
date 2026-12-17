"""ReachMee (Talentech): https://webNNN.reachmee.com/ext/I<n>/<customer>/
main?site=<site>&validator=<hash>. The validator is part of the public career
site's address (the page 404s without it), so a board is all four of them:
<host>/I<n>/<customer>/<site>/<validator>. The list is an HTML table and each
posting page carries its text."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor
from .detail import div_inner, enrich, text

HOST = re.compile(r"^web\d+\.reachmee\.com$")
PATH = re.compile(r"^/ext/(I\d+)/(\d+)/")
BOARD = re.compile(r"^(web\d+)/(I\d+)/(\d+)/(\d+)/([0-9a-f]{16,64})$", re.I)
ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
HEAD = re.compile(r"<th[^>]*>(.*?)</th>", re.S)
LINK = re.compile(
    r"<a\s+href='([^']*[?&]job_id=\d+[^']*)'[^>]*>(.*?)</a>", re.S
)
PLACE = re.compile(
    r"location|place|city|town|ort|plats|stad|sted|lieu|ciudad", re.I
)
BODY = re.compile(r'class="jobad-body"')


def _origin(board: str) -> str:
    host, inst, cust, _, _ = board.split("/")
    return f"https://{host}.reachmee.com/ext/{inst}/{cust}"


def _qs(board: str) -> str:
    return f"site={board.split('/')[3]}&validator={board.split('/')[4]}"


def _detail(url: str) -> dict:
    """The text of one posting page. {} when it cannot be read."""
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        body = div_inner(r.text, BODY)
    except Exception:  # one posting page failing is not a failed board
        return {}
    body = re.sub(r'<p class="(?:prefix|suffix)-text">\s*</p>', "", body or "")
    desc = clean_html(body)
    return {"description": desc} if desc else {}


class ReachMee(Vendor):
    name = "reachmee"
    label = "ReachMee"
    example = "web103/I003/304/2/a88010a77db86763b030e23bda1bd2ba"
    hint = (
        "Take the career site's address, "
        "webNNN.reachmee.com/ext/I003/304/main?site=2&validator=<hash>, and "
        "enter webNNN/I003/304/<site>/<validator>."
    )
    public_url_tpl = ""
    cdx_queries = (("reachmee.com", "domain"),)
    case_sensitive = True
    uses_previous = True

    def board_from_url(self, url):
        u = urlsplit(url)
        host = (u.hostname or "").lower()
        m = PATH.match(u.path)
        if not HOST.match(host) or not m:
            return None
        q = parse_qs(u.query)
        site = (q.get("site") or [""])[0]
        validator = (q.get("validator") or [""])[0].lower()
        if not site.isdigit() or not re.fullmatch(
            r"[0-9a-f]{16,64}", validator
        ):
            return None
        return "/".join(
            (host.split(".")[0], m.group(1), m.group(2), site, validator)
        )

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/")
        if "reachmee.com" in s:
            s = self.board_from_url(s if "://" in s else "https://" + s) or s
        m = BOARD.match(s)
        if not m:
            raise ValueError(f"{slug!r} is not a ReachMee board. {self.hint}")
        host, inst, cust, site, validator = m.groups()
        return (
            f"{host.lower()}/{inst.upper()}/{cust}/{site}/{validator.lower()}"
        )

    def public_url(self, board):
        return f"{_origin(board)}/main?{_qs(board)}"

    def fetch(self, board, previous=None):
        r = http.get(f"{_origin(board)}/main?{_qs(board)}&lang=EN")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        page = r.text
        heads = [text(h) for h in HEAD.findall(page.split("<tbody", 1)[0])]
        where = next((i for i, h in enumerate(heads) if PLACE.search(h)), None)
        t = re.search(r"<title>(.*?)</title>", page, re.S)
        company = text(t.group(1)).split("|")[0].strip() if t else ""
        listed, seen = [], set()
        for row in ROW.findall(page.split("<tbody", 1)[-1]):
            m = LINK.search(row)
            if not m:
                continue
            url = m.group(1).replace("&amp;", "&")
            if url in seen:
                continue
            seen.add(url)
            cells = [text(c) for c in CELL.findall(row)]
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=text(m.group(2)),
                    company=company or board.split("/")[2],
                    location=(
                        cells[where]
                        if where is not None and where < len(cells)
                        else ""
                    ),
                    url=url,
                )
            )
        return enrich(listed, previous, _detail)
