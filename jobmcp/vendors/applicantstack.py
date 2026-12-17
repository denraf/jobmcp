"""ApplicantStack: https://<slug>.applicantstack.com/x/openings lists the open
postings in a table (`?pge=N` pages it); each posting page
(/x/detail/<id>) carries its text as JSON-LD."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlsplit

from .. import http
from ..models import Job
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import enrich, page_detail, text

DOMAIN = "applicantstack.com"
NOT_BOARDS = {"public", "go", "info", "hire", "login", "secure"}
MAX_PAGES = 50
TABLE = re.compile(r'<table[^>]*id="data-table".*?</table>', re.S | re.I)
HEAD = re.compile(r"<th\b[^>]*>(.*?)</th>", re.S | re.I)
ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
CELL = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S | re.I)
LINK = re.compile(
    r'<a\b[^>]*href="([^"]*/x/detail/([A-Za-z0-9]+))[^"]*"[^>]*>(.*?)</a>',
    re.S | re.I,
)


class ApplicantStack(SubdomainVendor):
    name = "applicantstack"
    label = "ApplicantStack"
    example = "tapclicks"
    hint = "It is the subdomain: <slug>.applicantstack.com."
    public_url_tpl = "https://{board}.applicantstack.com/x/openings"
    base_domains = (DOMAIN,)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    @staticmethod
    def parse_list(html: str, board: str) -> list[tuple[str, str, str]]:
        """[(url, title, location)] of one page of the openings table."""
        m = TABLE.search(html or "")
        if not m:
            return []
        table = m.group(0)
        heads = [text(h).lower().rstrip("▴▾ ") for h in HEAD.findall(table)]
        loc_at = next(
            (i for i, h in enumerate(heads) if h.startswith("location")), -1
        )
        out = []
        for row in ROW.findall(table):
            link = LINK.search(row)
            if not link:
                continue
            cells = CELL.findall(row)
            where = text(cells[loc_at]) if 0 <= loc_at < len(cells) else ""
            url = f"https://{board}.{DOMAIN}/x/detail/{link.group(2)}"
            out.append((url, text(unescape(link.group(3))), where))
        return out

    def fetch(self, board, previous=None):
        host = f"{board}.{DOMAIN}"
        listed, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            url = f"https://{host}/x/openings?pge={page}"
            r = get_page_response(url, board)
            rows = self.parse_list(r, board)
            fresh = [row for row in rows if row[0] not in seen]
            if not fresh:
                break
            for u, title, where in fresh:
                seen.add(u)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=title,
                        company=board,
                        location=where,
                        url=u,
                    )
                )
        else:
            raise SoftBlocked(f"{board}: no end to the listing")
        return enrich(listed, previous, page_detail)


def get_page_response(url: str, board: str) -> str:
    """The openings page; BoardGone when the tenant redirects away (a closed
    or unknown tenant lands on a 'not found' page)."""
    r = http.get(url)
    if r.status_code in (404, 410):
        raise BoardGone(board)
    r.raise_for_status()
    final = getattr(r, "url", "") or url
    if (
        urlsplit(final).hostname != urlsplit(url).hostname
        or "not_found" in final
        or "not-found" in final
    ):
        raise BoardGone(board)
    return r.text
