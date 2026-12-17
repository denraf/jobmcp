"""Rheinmetall: https://www.rheinmetall.com/en/career/vacancies, as one board,
"rheinmetall".

The vacancies page lists ten postings a page (?page=1, 2, ...) with title,
company and place; sort=date keeps the paging steady (the default order
repeats postings across pages). The page of each posting carries a
JSON-LD JobPosting; only postings not seen before have it fetched, a
hundred per run, so the board fills in over a few syncs. Only the English
pages are used (Rheinmetall's robots.txt closes the other
translations of a posting)."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor
from .detail import enrich, json_ld_posting, ld_fields

RHEINMETALL_MIN_INTERVAL = 1.0
ORIGIN = "https://www.rheinmetall.com"
LIST = f"{ORIGIN}/en/career/vacancies"
HOSTS = ("www.rheinmetall.com", "rheinmetall.com")
POSTING = re.compile(r"^/[a-z]{2}(?:_[a-z]{2})?/job/[^/?#]+/(\d+)/?$")
CARD = re.compile(
    r'<a href="(/[a-z]{2}/job/[^"]+/\d+)"[^>]*print-avoid-page-break'
    r" flex-grow[^>]*>(.*?)</a>(.*?)(?=<a href=|$)",
    re.S,
)
TITLE = re.compile(r'md:text-xl mb-2">(.*?)</div>', re.S)
WHO = re.compile(r'class="flex flex-wrap mr-6">(.*?)</div>', re.S)
MAX_PAGES = 250
DETAIL_PER_RUN = 100
DETAIL_THREADS = 2

GATE = http.Gate(
    "www.rheinmetall.com",
    min_interval=RHEINMETALL_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_list(html: str) -> list[tuple[str, str, str, str]]:
    """[(url, title, company, place)] of one list page."""
    out = []
    for m in CARD.finditer(html or ""):
        t, w = TITLE.search(m.group(2)), WHO.search(m.group(3))
        company, _, place = _txt(w.group(1)).partition("|") if w else ("",) * 3
        out.append(
            (
                ORIGIN + unescape(m.group(1)),
                _txt(t.group(1)) if t else "",
                company.strip(),
                place.strip(),
            )
        )
    return out


def posting_detail(url: str) -> dict:
    """The text and date of one posting; the card has the better place."""
    try:
        r = http.get(url, retries=2, gate=GATE)
        if r.status_code != 200:
            return {}
        it = json_ld_posting(r.text)
        f = ld_fields(it) if it else {}
        return {
            k: f[k] for k in ("description", "posted_at", "title") if k in f
        }
    except Exception:
        return {}


class Rheinmetall(Vendor):
    name = "rheinmetall"
    heavy = True
    label = "Rheinmetall"
    example = "rheinmetall"
    hint = (
        "There is one board for all of Rheinmetall's postings: "
        "use rheinmetall."
    )
    public_url_tpl = LIST
    cdx_queries = (("www.rheinmetall.com/en/job/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS:
            return None
        return "rheinmetall" if POSTING.match("/" + "/".join(segs)) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "rheinmetall":
            raise ValueError(
                f"{slug!r} is not a valid Rheinmetall board. {self.hint}"
            )
        return "rheinmetall"

    def fetch(self, board, previous=None):
        listed, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            r = http.get(
                LIST,
                params={"page": page, "sort": "date"},
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            # the date order shifts a little mid-walk: a few repeats are
            # fine, a page of nothing but repeats ends the walk
            rows = [x for x in parse_list(r.text) if x[0] not in seen]
            if not rows:
                break
            for url, title, company, place in rows:
                seen.add(url)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=title,
                        company=company or "Rheinmetall",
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
