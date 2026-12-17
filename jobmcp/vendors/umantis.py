"""Umantis (Haufe): https://recruitingapp-<n>[.de].umantis.com/Jobs/All lists
the open postings, ten to a page; each page names the link to the next one.
The list is the same markup on every tenant, the posting pages are not (each
customer has its own template), so only title and link are read."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urljoin

from .. import http
from ..models import Job
from .base import BoardGone, Vendor

HOST = re.compile(r"^recruitingapp-(\d+)((?:\.[a-z]{2})?)\.umantis\.com$")
BOARD = re.compile(r"^(\d+)((?:\.[a-z]{2})?)$")
LINK = re.compile(r"<a\b[^>]*HSTableLinkSubTitle[^>]*>", re.I)
HREF = re.compile(r'href="([^"]+)"')
TEXT = re.compile(r">([^<]*)</a>")
NEXT = re.compile(r'data-pagination-next-href="([^"]+)"')
MAX_PAGES = 60


class Umantis(Vendor):
    name = "umantis"
    label = "Umantis"
    example = "5315.de"
    hint = (
        "It is the number in recruitingapp-<n>.umantis.com, followed by the "
        "region when the host has one: recruitingapp-5315.de.umantis.com is "
        "5315.de."
    )
    cdx_queries = (("umantis.com", "domain"),)

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        m = HOST.match(host)
        return m.group(1) + m.group(2) if m else None

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/").lower()
        if not BOARD.match(s):
            raise ValueError(
                f"{slug!r} is not a valid umantis board. {self.hint}"
            )
        return s

    @staticmethod
    def host(board: str) -> str:
        num, _, region = board.partition(".")
        return (
            f"recruitingapp-{num}"
            + (f".{region}" if region else "")
            + (".umantis.com")
        )

    def public_url(self, board):
        return f"https://{self.host(board)}/Jobs/All"

    @staticmethod
    def parse(html: str, base: str) -> list[tuple[str, str]]:
        out = []
        for m in LINK.finditer(html):
            href = HREF.search(m.group(0))
            title = TEXT.match(html, m.end() - 1)
            if href and title and title.group(1).strip():
                out.append(
                    (
                        urljoin(base, unescape(href.group(1))),
                        unescape(title.group(1)).strip(),
                    )
                )
        return out

    def fetch(self, board):
        url = self.public_url(board)
        seen: dict[str, str] = {}
        for _ in range(MAX_PAGES):
            r = http.get(url)
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            final = (getattr(r, "url", "") or url).split("/")[2]
            if final in ("umantis.com", "www.umantis.com"):
                raise BoardGone(board)  # the tenant redirects to the vendor
            rows = self.parse(r.text, url)
            fresh = [(u, t) for u, t in rows if u not in seen]
            seen.update(fresh)
            nxt = NEXT.search(r.text)
            if not fresh or not nxt:
                break
            url = urljoin(url, unescape(nxt.group(1)).split("#")[0])
        return [
            Job(
                vendor=self.name,
                board=board,
                title=t,
                company=board,
                location="",
                url=u,
            )
            for u, t in seen.items()
        ]
