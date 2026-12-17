"""Dassault Systemes: https://www.3ds.com/careers/jobs, as one board,
"dassault".

The careers page reads its postings from the Exalead card search service
behind www.3ds.com/apisearch: English career cards, a page at a time, each
with the full text of the posting."""

from __future__ import annotations

import os
import re

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor

ORIGIN = "https://www.3ds.com"
API = f"{ORIGIN}/apisearch/card_search_api"
QUERY = '#all card_content_lang:en  (card_content_type="career") '
PAGE = 100
MAX_PAGES = 30  # 3,000 postings; Dassault lists about 600
POSTING = re.compile(r"/careers/jobs/[a-z0-9-]*?-?(\d{4,})/?$", re.I)
HOSTS = ("www.3ds.com", "3ds.com")
MIN_INTERVAL = float(os.environ.get("JOBMCP_DASSAULT_INTERVAL", "1.0"))

GATE = http.Gate(
    "3ds.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=6,
)


def _metas(hit: dict) -> dict:
    """The first value of each meta of a hit."""
    out: dict = {}
    for m in hit.get("metas") or []:
        if isinstance(m, dict) and m.get("name"):
            out.setdefault(m["name"], m.get("value"))
    return out


def _iso(s) -> str:
    """'2026/12/11 10:12:28' -> '2026-12-11T10:12:28'."""
    m = re.match(r"(\d{4})/(\d\d)/(\d\d)(?: (\d\d:\d\d:\d\d))?", str(s or ""))
    if not m:
        return ""
    day = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return f"{day}T{m.group(4)}" if m.group(4) else day


def to_job(vendor: str, board: str, hit: dict) -> Job | None:
    m = _metas(hit)
    url = str(m.get("content_cta_1_url") or "").strip()
    title = clean_html(m.get("content_title")).strip()
    if not url.startswith("https://") or not title:
        return None
    return Job(
        vendor=vendor,
        board=board,
        title=title,
        company="Dassault Systèmes",
        location=str(m.get("content_info_2_value") or "").strip(),
        url=url,
        posted_at=_iso(m.get("content_start_datetime")),
        description=clean_html(m.get("content_summary")),
    )


class Dassault(Vendor):
    name = "dassault"
    label = "Dassault Systèmes"
    example = "dassault"
    hint = (
        "There is one board for all of Dassault Systèmes's postings: use "
        "dassault."
    )
    public_url_tpl = "https://www.3ds.com/careers/jobs"
    cdx_queries = (("www.3ds.com/careers/jobs/", "prefix"),)

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        path = url.split("?")[0].split("#")[0]
        if host in HOSTS and POSTING.search(path):
            return "dassault"
        return None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "dassault":
            raise ValueError(
                f"{slug!r} is not a valid Dassault Systèmes board. {self.hint}"
            )
        return "dassault"

    def fetch(self, board, previous=None):
        jobs, seen = [], set()
        for page in range(MAX_PAGES):
            r = http.get(
                API,
                params={
                    "q": QUERY,
                    "b": page * PAGE,
                    "hf": PAGE,
                    "output_format": "json",
                },
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or "hits" not in data:
                raise SoftBlocked(f"{board}: the answer has no hits")
            hits = data.get("hits") or []
            for h in hits:
                job = to_job(self.name, board, h)
                if job and job.url not in seen:
                    seen.add(job.url)
                    jobs.append(job)
            if len(hits) < PAGE or (page + 1) * PAGE >= (
                data.get("nhits") or 0
            ):
                break
        if not jobs:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return jobs
