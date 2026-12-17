"""Atlassian: https://www.atlassian.com/company/careers, as one board,
"atlassian".

Atlassian's careers page reads its postings, text included, from one JSON
list (iCIMS behind it), about two hundred of them, so a sync is one request."""

from __future__ import annotations

import os
import re

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor

ORIGIN = "https://www.atlassian.com"
API = f"{ORIGIN}/endpoint/careers/listings"
POSTING = re.compile(r"/company/careers/details?/(\d+)")
HOSTS = ("www.atlassian.com", "atlassian.com")
MIN_INTERVAL = float(os.environ.get("JOBMCP_ATLASSIAN_INTERVAL", "1.0"))

GATE = http.Gate(
    "atlassian.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=4,
)


def _place(raw: str) -> str:
    """'Manila - Philippines -   Manila,  1634 Philippines' -> 'Manila,
    Philippines'; 'Remote - Remote' -> 'Remote'."""
    parts = [x.strip() for x in (raw or "").split(" - ")]
    city = parts[0]
    country = parts[1] if len(parts) > 1 else ""
    if country and country.lower() != city.lower():
        return f"{city}, {country}"
    return city


def to_job(vendor: str, board: str, p: dict) -> Job | None:
    pid, title = p.get("id"), (p.get("title") or "").strip()
    if not pid or not title:
        return None
    places = []
    for raw in p.get("locations") or []:
        place = _place(raw)
        if place and place not in places:
            places.append(place)
    body = "\n\n".join(
        clean_html(p.get(k))
        for k in ("overview", "responsibilities", "qualifications")
        if p.get(k)
    )
    return Job(
        vendor=vendor,
        board=board,
        title=title,
        company="Atlassian",
        location=" / ".join(places),
        url=f"{ORIGIN}/company/careers/details/{pid}",
        description=body,
    )


class Atlassian(Vendor):
    name = "atlassian"
    label = "Atlassian"
    example = "atlassian"
    hint = "There is one board for all of Atlassian's postings: use atlassian."
    public_url_tpl = "https://www.atlassian.com/company/careers/all-jobs"
    cdx_queries = (("www.atlassian.com/company/careers/details/", "prefix"),)

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "atlassian" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "atlassian":
            raise ValueError(
                f"{slug!r} is not a valid Atlassian board. {self.hint}"
            )
        return "atlassian"

    def fetch(self, board, previous=None):
        r = http.get(API, retries=2, gate=GATE)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, list):
            raise SoftBlocked(f"{board}: the answer is not a list")
        jobs, seen = [], set()
        for p in data:
            job = to_job(self.name, board, p) if isinstance(p, dict) else None
            if job and job.url not in seen:
                seen.add(job.url)
                jobs.append(job)
        if not jobs:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return jobs
