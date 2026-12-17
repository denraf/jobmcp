"""Deutsche Bahn: https://db.jobs, as one board, "deutschebahn".

db.jobs' own job search (the page behind its "Stellensuche") is a plain HTML
list: /service/search/de-de/5441588 gives up to 100 postings a page with
title, place, employer and link. The search stops at 3100 hits, so when the
group has more, the same list sorted the other way is read for the rest.
Each posting's own page carries a JSON-LD JobPosting; only postings not seen
before have it fetched, a couple of hundred per run, so the board fills in
over a few syncs."""

from __future__ import annotations

import re
from datetime import date
from html import unescape

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor
from .detail import enrich, page_detail

DB_MIN_INTERVAL = 1.0
ORIGIN = "https://db.jobs"
SEARCH = f"{ORIGIN}/service/search/de-de/5441588"
PAGE = 100
MAX_PAGES = 40
DETAIL_PER_RUN = 200
DETAIL_THREADS = 2
HOSTS = ("db.jobs", "www.db.jobs")
POSTING = re.compile(r"^/[a-z]{2}-[a-z]{2}/Suche/[^/?#]+-\d+/?$")
HIT = re.compile(
    r'<a href="(/[a-z]{2}-[a-z]{2}/Suche/[^"]+)"[^>]*?'
    r'data-job-id="(\d+)"([^>]*)>(.*?)</a>',
    re.S,
)
UNPUB = re.compile(r'data-unpub-external-date="(\d\d)\.(\d\d)\.(\d{4})"')
TITLE = re.compile(r'm-search-hit__title-text"\s*>\s*(.*?)\s*</span>', re.S)
ITEM = re.compile(
    r'<li class="m-search-hit__item">\s*<i [^>]*?'
    r'aria-label="([^"]*)"[^>]*></i>\s*(.*?)\s*</li>',
    re.S,
)
TOTAL = re.compile(r'data-hits="(\d+)"')

GATE = http.Gate(
    "db.jobs",
    min_interval=DB_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_hits(html: str) -> list[dict]:
    """The postings of one result page: id, url, title, place, employer,
    and the date the posting goes offline (ISO) when the list says it."""
    out = []
    for m in HIT.finditer(html or ""):
        href, jid, attrs, body = m.groups()
        t = TITLE.search(body)
        place = employer = ""
        for label, val in ITEM.findall(body):
            if label == "Arbeitsort":
                place = _txt(val)
            elif label.startswith("Arbeitgeber"):
                employer = _txt(val)
        u = UNPUB.search(attrs)
        out.append(
            {
                "id": jid,
                "url": ORIGIN + unescape(href),
                "title": _txt(t.group(1)) if t else "",
                "place": place,
                "employer": employer,
                "until": f"{u.group(3)}-{u.group(2)}-{u.group(1)}"
                if u
                else "",
            }
        )
    return out


def posting_detail(url: str) -> dict:
    return page_detail(url, gate=GATE)


class DeutscheBahn(Vendor):
    name = "deutschebahn"
    heavy = True
    label = "Deutsche Bahn"
    example = "deutschebahn"
    hint = (
        "There is one board for all of Deutsche Bahn's postings: "
        "use deutschebahn."
    )
    public_url_tpl = f"{ORIGIN}/de-de"
    cdx_queries = (("db.jobs/de-de/Suche/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS:
            return None
        ok = POSTING.match("/" + "/".join(segs))
        return "deutschebahn" if ok else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "deutschebahn":
            raise ValueError(
                f"{slug!r} is not a valid Deutsche Bahn board. {self.hint}"
            )
        return "deutschebahn"

    def _pages(self, sort: str, seen: dict, total_hint: list):
        for page in range(MAX_PAGES):
            r = http.get(
                SEARCH,
                params={
                    "query": "",
                    "pageNum": page,
                    "itemsPerPage": PAGE,
                    "sort": sort,
                },
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            m = TOTAL.search(r.text)
            if m:
                total_hint[0] = int(m.group(1))
            rows = parse_hits(r.text)
            for h in rows:
                seen.setdefault(h["id"], h)
            if len(rows) < PAGE or len(seen) >= (total_hint[0] or 0):
                return

    def fetch(self, board, previous=None):
        seen: dict[str, dict] = {}
        total = [0]
        self._pages("pubExternalDate_tdt DESC", seen, total)
        if total[0] and len(seen) < total[0]:
            # the search cuts off at 3100 hits: read the other end too
            self._pages("pubExternalDate_tdt ASC", seen, total)
        today = date.today().isoformat()
        listed = [
            Job(
                vendor=self.name,
                board=board,
                title=h["title"],
                company=h["employer"] or "Deutsche Bahn",
                location=h["place"],
                url=h["url"],
            )
            for h in seen.values()
            if not h["until"] or h["until"] >= today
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
