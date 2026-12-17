"""TKMS (thyssenkrupp Marine Systems): https://jobs.tkmsgroup.com, as one
board, "tkms".

The site's robots.txt closes /api/, where its search lives, so the posting
list is the sitemap the site publishes (/sitemap.xml), and each posting's own
page carries its title, place and text as JSON-LD. Only postings not seen
before have their page fetched, a couple of hundred per run, so the board
fills in over a few syncs; until then a posting has the title its address
spells."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor
from .detail import enrich, page_detail

TKMS_MIN_INTERVAL = 1.0
ORIGIN = "https://jobs.tkmsgroup.com"
SITEMAP = f"{ORIGIN}/sitemap.xml"
HOSTS = ("jobs.tkmsgroup.com",)
POSTING = re.compile(r"^/(?:en|de)/job/([^/?#]+)/([A-Za-z0-9]+)/?$")
LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
DETAIL_PER_RUN = 200
DETAIL_THREADS = 2

GATE = http.Gate(
    "jobs.tkmsgroup.com",
    min_interval=TKMS_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def parse_sitemap(xml: str) -> list[tuple[str, str]]:
    """[(url, title spelled by the slug)] of the postings in the sitemap."""
    out, seen = [], set()
    for m in LOC.finditer(xml or ""):
        url = unescape(m.group(1))
        p = POSTING.match(url.removeprefix(ORIGIN))
        if not url.startswith(ORIGIN) or not p or url in seen:
            continue
        seen.add(url)
        title = p.group(1).replace("_", "/").replace("-", " ")
        out.append((url, re.sub(r"\s+", " ", title).strip()))
    return out


def posting_detail(url: str) -> dict:
    return page_detail(url, gate=GATE)


class Tkms(Vendor):
    name = "tkms"
    heavy = True
    label = "TKMS"
    example = "tkms"
    hint = "There is one board for all of TKMS's postings: use tkms."
    public_url_tpl = f"{ORIGIN}/en"
    cdx_queries = (("jobs.tkmsgroup.com/en/job/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS:
            return None
        return "tkms" if POSTING.match("/" + "/".join(segs)) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "tkms":
            raise ValueError(
                f"{slug!r} is not a valid TKMS board. {self.hint}"
            )
        return "tkms"

    def fetch(self, board, previous=None):
        r = http.get(SITEMAP, retries=2, gate=GATE)
        r.raise_for_status()
        listed = [
            Job(
                vendor=self.name,
                board=board,
                title=title,
                company="TKMS",
                location="",
                url=url,
            )
            for url, title in parse_sitemap(r.text)
        ]
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the sitemap")
        return enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
