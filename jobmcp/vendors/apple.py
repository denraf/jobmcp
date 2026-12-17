"""Apple Jobs: https://jobs.apple.com, as one board, "apple".

The search page is rendered on the server and carries its results as the
JSON that the page hydrates from (twenty postings a page, with the summary of
each). The newest come first, and the pages are read one after another,
politely, until the answer runs out."""

from __future__ import annotations

import json
import os
import re

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor

ORIGIN = "https://jobs.apple.com"
SEARCH = f"{ORIGIN}/en-us/search"
PAGE = 20  # what the site gives on a page
MAX_PAGES = 400  # about 8,000 postings
POSTING = re.compile(r"/details/(\d+(?:-\d+)?)")
HOSTS = ("jobs.apple.com",)
HYDRATION = re.compile(
    r'__staticRouterHydrationData\s*=\s*JSON\.parse\("((?:[^"\\]|\\.)*)"\)'
)
MIN_INTERVAL = float(os.environ.get("JOBMCP_APPLE_INTERVAL", "1.5"))

GATE = http.Gate(
    "jobs.apple.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def parse_page(html: str) -> dict:
    """The search results of a page: {"total": n, "rows": [...]}. Raises
    SoftBlocked when the page is not a results page."""
    m = HYDRATION.search(html or "")
    if not m:
        raise SoftBlocked("apple: the page has no search results in it")
    try:
        # a JavaScript string literal holding JSON: decode twice
        data = json.loads(json.loads(f'"{m.group(1)}"'))
        search = data["loaderData"]["search"]
        return {
            "total": int(search.get("totalRecords") or 0),
            "rows": search.get("searchResults") or [],
        }
    except (ValueError, KeyError, TypeError) as e:
        raise SoftBlocked(f"apple: unreadable search results ({e})")


def _place(p: dict) -> str:
    names = []
    for loc in p.get("locations") or []:
        bits = [
            loc.get("city"),
            loc.get("stateProvince"),
            loc.get("countryName") or loc.get("name"),
        ]
        name = ", ".join(b.strip() for b in bits if b and b.strip())
        if name and name not in names:
            names.append(name)
    where = " / ".join(names)
    return f"Remote {where}".strip() if p.get("homeOffice") else where


def to_job(vendor: str, board: str, p: dict) -> Job | None:
    pid = str(p.get("positionId") or "")
    title = (p.get("postingTitle") or "").strip()
    if not pid or not title or p.get("postExternal") is False:
        return None
    slug = p.get("transformedPostingTitle") or ""
    return Job(
        vendor=vendor,
        board=board,
        title=title,
        company="Apple",
        location=_place(p),
        url=f"{ORIGIN}/en-us/details/{pid}" + (f"/{slug}" if slug else ""),
        posted_at=str(p.get("postDateInGMT") or ""),
        description=clean_html(p.get("jobSummary")),
    )


class Apple(Vendor):
    name = "apple"
    heavy = True
    label = "Apple Jobs"
    example = "apple"
    hint = "There is one board for all of Apple's postings: use apple."
    public_url_tpl = "https://jobs.apple.com/en-us/search"
    cdx_queries = (("jobs.apple.com/en-us/details/", "prefix"),)

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "apple" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "apple":
            raise ValueError(
                f"{slug!r} is not a valid Apple board. {self.hint}"
            )
        return "apple"

    def fetch(self, board, previous=None):
        jobs, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            r = http.get(
                SEARCH,
                params={"page": page, "sort": "newest"},
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            got = parse_page(r.text)
            for p in got["rows"]:
                job = to_job(self.name, board, p)
                if job and job.url not in seen:
                    seen.add(job.url)
                    jobs.append(job)
            if len(got["rows"]) < PAGE or page * PAGE >= got["total"]:
                break
        if not jobs:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return jobs
