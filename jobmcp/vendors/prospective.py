"""Prospective (Swiss employer career centres): https://<slug>.prospective.ch.
index.cfm lists the open postings as HTML, a page at a time (the pager's
"next" link carries the offset). Each posting links to the employer's own
site, so the list is all there is to read."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from .. import http
from ..models import Job
from .base import BoardGone, SubdomainVendor
from .detail import text

NOT_BOARDS = {"www", "api", "app", "direktlink", "static", "cdn"}
MAX_PAGES = 50
ITEM = '<div class="platform-item">'
TITLE = re.compile(
    r'class="itemlist_jobtitle">\s*<a\s+href="([^"]+)"[^>]*>(.*?)</a>', re.S
)
PLACE = re.compile(r'class="itemlist_arbeitsort">(.*?)</div>', re.S)
NEXT = re.compile(r"<a\s+href='([^']+)'\s+class='backfor-more'", re.S)


class Prospective(SubdomainVendor):
    name = "prospective"
    label = "Prospective"
    example = "ringier"
    hint = "It is the subdomain: <slug>.prospective.ch."
    public_url_tpl = "https://{board}.prospective.ch/index.cfm?wlgo=1"
    base_domains = ("prospective.ch",)

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    def fetch(self, board):
        origin = f"https://{board}.prospective.ch"
        nxt = f"{origin}/index.cfm?sprCd=en&wlgo=1"
        out, seen = [], set()
        for _ in range(MAX_PAGES):
            r = http.get(nxt)
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            page = r.text
            if "<title>Fehlermeldung" in page:  # no such tenant
                raise BoardGone(board)
            for block in page.split(ITEM)[1:]:
                m = TITLE.search(block)
                if not m:
                    continue
                url = urljoin(origin + "/", m.group(1).replace("&amp;", "&"))
                if url in seen:
                    continue
                seen.add(url)
                where = PLACE.search(block)
                out.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=text(m.group(2)),
                        company=board,
                        location=text(where.group(1)) if where else "",
                        url=url,
                    )
                )
            more = NEXT.search(page)
            if not more:
                break
            nxt = urljoin(origin + "/", more.group(1).replace("&amp;", "&"))
        return out
