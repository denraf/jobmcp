"""Heckler & Koch: https://www.heckler-koch.com/de/Unternehmen/Karriere/
Stellenangebote, as one board, "heckler-koch".

The company page lists every open posting (title and link) in its HTML; the
postings themselves live on karriere.heckler-koch.com, whose pages carry a
JSON-LD JobPosting. The company's robots.txt closes URLs with a query string,
so none is used. Only postings not seen before have their page fetched."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor
from .detail import enrich, page_detail

HK_MIN_INTERVAL = 1.0
LIST = "https://www.heckler-koch.com/de/Unternehmen/Karriere/Stellenangebote"
HOSTS = ("karriere.heckler-koch.com",)
POSTING = re.compile(r"^/(?:[a-z]{2}/)?jobposting/([0-9a-f]{20,})/?$")
CARD = re.compile(
    r'<a [^>]*href="(https://karriere\.heckler-koch\.com/jobposting/'
    r'[0-9a-f]{20,})"[^>]*>(.*?)</a>',
    re.S,
)
TITLE = re.compile(r"<h3[^>]*>(.*?)</h3>", re.S)
DETAIL_PER_RUN = 60
DETAIL_THREADS = 2

GATE = http.Gate(
    "heckler-koch.com",
    min_interval=HK_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_list(html: str) -> list[tuple[str, str]]:
    """[(url, title)] of the list page, each posting once."""
    out, seen = [], set()
    for m in CARD.finditer(html or ""):
        url = m.group(1)
        t = TITLE.search(m.group(2))
        if url in seen or not t:
            continue
        seen.add(url)
        out.append((url, _txt(t.group(1))))
    return out


def posting_detail(url: str) -> dict:
    return page_detail(url, gate=GATE)


class HecklerKoch(Vendor):
    name = "heckler-koch"
    label = "Heckler & Koch"
    example = "heckler-koch"
    hint = (
        "There is one board for all of Heckler & Koch's postings: "
        "use heckler-koch."
    )
    public_url_tpl = LIST
    cdx_queries = (("karriere.heckler-koch.com/jobposting/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS:
            return None
        return "heckler-koch" if POSTING.match("/" + "/".join(segs)) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "heckler-koch":
            raise ValueError(
                f"{slug!r} is not a valid Heckler & Koch board. {self.hint}"
            )
        return "heckler-koch"

    def fetch(self, board, previous=None):
        r = http.get(LIST, retries=2, gate=GATE)
        r.raise_for_status()
        listed = [
            Job(
                vendor=self.name,
                board=board,
                title=title,
                company="Heckler & Koch",
                location="",
                url=url,
            )
            for url, title in parse_list(r.text)
        ]
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
