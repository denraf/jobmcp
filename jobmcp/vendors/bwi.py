"""BWI GmbH: https://www.bwi.de/karriere/stellenangebote, as one board, "bwi".

The list page shows fifteen open postings at a time (title, place, link) and
is paged with tx_bwi_joblist[page]. Its JSON-LD CollectionPage names more
postings than are open (closed ones still sit in it), so it is not used for
the list. Each posting's own page carries a JSON-LD JobPosting; only postings
not seen before have it fetched, a few dozen per run."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urljoin

from .. import http
from .base import SoftBlocked, Vendor
from ..models import Job
from .detail import enrich, page_detail

BWI_MIN_INTERVAL = 1.0
ORIGIN = "https://www.bwi.de"
LIST = f"{ORIGIN}/karriere/stellenangebote"
HOSTS = ("www.bwi.de", "bwi.de")
POSTING = re.compile(r"^/karriere/stellenangebote/job/[^/?#]+-\d{4,}/?$")
TEASER = re.compile(
    r'class="jobTeaserLink"\s+href="([^"]+)"(.*?)</a>', re.S | re.I
)
TITLE = re.compile(r'class="jobTeaserTitle[^"]*"[^>]*>(.*?)</div>', re.S)
PLACE = re.compile(r'class="jobTeaserLocation"[^>]*>(.*?)</div>', re.S)
MAX_PAGES = 40
DETAIL_PER_RUN = 100
DETAIL_THREADS = 2

GATE = http.Gate(
    "www.bwi.de",
    min_interval=BWI_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(s or "")).strip()


def parse_list(html: str) -> list[tuple[str, str, str]]:
    """[(absolute url, title, place)] of one list page."""
    out = []
    for m in TEASER.finditer(html or ""):
        href = unescape(m.group(1)).strip()
        if not POSTING.match(href):
            continue
        t, p = TITLE.search(m.group(2)), PLACE.search(m.group(2))
        out.append(
            (
                urljoin(ORIGIN, href),
                _txt(t.group(1)) if t else "",
                _txt(p.group(1)) if p else "",
            )
        )
    return out


def posting_detail(url: str) -> dict:
    return page_detail(url, gate=GATE)


class Bwi(Vendor):
    name = "bwi"
    label = "BWI"
    example = "bwi"
    hint = "There is one board for all of BWI's postings: use bwi."
    public_url_tpl = LIST
    cdx_queries = (("www.bwi.de/karriere/stellenangebote/job/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS:
            return None
        return "bwi" if POSTING.match("/" + "/".join(segs)) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "bwi":
            raise ValueError(f"{slug!r} is not a valid BWI board. {self.hint}")
        return "bwi"

    def fetch(self, board, previous=None):
        listed, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            r = http.get(
                LIST,
                params={"tx_bwi_joblist[page]": page},
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            rows = [x for x in parse_list(r.text) if x[0] not in seen]
            if not rows:
                break
            for url, title, place in rows:
                seen.add(url)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=title,
                        company="BWI GmbH",
                        location=place,
                        url=url,
                    )
                )
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
