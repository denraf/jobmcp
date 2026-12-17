"""IBM Careers: https://careers.ibm.com, as one board, "ibm".

The careers search page asks IBM's search service for a hundred postings at a
time (newest first); the answer carries the title, place and the opening of
the text of each."""

from __future__ import annotations

import os
from urllib.parse import parse_qs, urlsplit

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor

API = "https://www-api.ibm.com/search/api/v2"
PAGE = 100  # the most the service gives at once
MAX_PAGES = 100  # the service stops at 10,000 results anyway
HOSTS = ("careers.ibm.com",)
SOURCE = [
    "url",
    "title",
    "dcdate",
    "description",
    "field_keyword_05",  # country
    "field_keyword_17",  # Hybrid / Remote / On-site
    "field_keyword_19",  # city
]
MIN_INTERVAL = float(os.environ.get("JOBMCP_IBM_INTERVAL", "1.0"))

GATE = http.Gate(
    "ibm careers",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=6,
)


def _job_id(url: str) -> str:
    q = parse_qs(urlsplit(url).query)
    return (q.get("jobId") or q.get("jobid") or [""])[0]


def to_job(vendor: str, board: str, src: dict) -> Job | None:
    url = (src.get("url") or "").strip()
    title = (src.get("title") or "").strip()
    if not url.startswith("https://") or not title or not _job_id(url):
        return None
    where = src.get("field_keyword_19") or src.get("field_keyword_05") or ""
    where = where.strip()
    if (src.get("field_keyword_17") or "").strip().lower() == "remote":
        where = f"Remote {where}".strip()
    return Job(
        vendor=vendor,
        board=board,
        title=title,
        company="IBM",
        location=where,
        url=url,
        posted_at=str(src.get("dcdate") or ""),
        description=clean_html(src.get("description")),
    )


class IBM(Vendor):
    name = "ibm"
    heavy = True
    label = "IBM Careers"
    example = "ibm"
    hint = "There is one board for all of IBM's postings: use ibm."
    public_url_tpl = "https://careers.ibm.com/careers/SearchJobs"
    cdx_queries = (("careers.ibm.com/careers/JobDetail", "prefix"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host in HOSTS and segs[:2] == ["careers", "JobDetail"]:
            return "ibm" if _job_id(url) else None
        return None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "ibm":
            raise ValueError(f"{slug!r} is not a valid IBM board. {self.hint}")
        return "ibm"

    def fetch(self, board, previous=None):
        jobs, seen = [], set()
        for page in range(MAX_PAGES):
            body = {
                "appId": "careers",
                "scopes": ["careers2"],
                "query": {"bool": {"must": []}},
                "size": PAGE,
                "from": page * PAGE,
                "sort": [{"dcdate": "desc"}],
                "lang": "zz",
                "all": True,
                "_source": SOURCE,
            }
            r = http.post(API, json=body, retries=2, gate=GATE)
            r.raise_for_status()
            data = r.json() or {}
            hits = data.get("hits")
            if not isinstance(hits, dict):
                raise SoftBlocked(f"{board}: the answer has no hits")
            rows = hits.get("hits") or []
            for h in rows:
                job = to_job(self.name, board, h.get("_source") or {})
                if job and job.url not in seen:
                    seen.add(job.url)
                    jobs.append(job)
            total = (hits.get("total") or {}).get("value") or 0
            if len(rows) < PAGE or (page + 1) * PAGE >= total:
                break
        if not jobs:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return jobs
