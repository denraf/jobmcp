"""Goldman Sachs: https://higher.gs.com, as one board, "goldmansachs".

higher.gs.com reads its roles from a GraphQL gateway (query GetRoles), which
answers a page of postings, text included, per request."""

from __future__ import annotations

import os
import re

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor

ORIGIN = "https://higher.gs.com"
API = "https://api-higher.gs.com/gateway/api/v1/graphql"
PAGE = 50
MAX_PAGES = 60
POSTING = re.compile(r"/roles/(\d+)")
HOSTS = ("higher.gs.com",)
QUERY = (
    "query GetRoles($searchQueryInput: RoleSearchQueryInput!) {"
    " roleSearch(searchQueryInput: $searchQueryInput) { totalCount items {"
    " roleId jobTitle status division jobFunction lastPostedDate"
    " descriptionHtml locations { city state country } } } }"
)
MIN_INTERVAL = float(os.environ.get("JOBMCP_GOLDMANSACHS_INTERVAL", "1.0"))

GATE = http.Gate(
    "higher.gs.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=4,
)


def _place(p: dict) -> str:
    names = []
    for loc in p.get("locations") or []:
        bits = [loc.get("city"), loc.get("state"), loc.get("country")]
        name = ", ".join(b.strip() for b in bits if b and b.strip())
        if name and name not in names:
            names.append(name)
    return " / ".join(names)


def to_job(vendor: str, board: str, p: dict) -> Job | None:
    m = re.match(r"(\d+)", str(p.get("roleId") or ""))
    title = (p.get("jobTitle") or "").strip()
    if not m or not title or p.get("status") not in (None, "POSTED"):
        return None
    return Job(
        vendor=vendor,
        board=board,
        title=title,
        company="Goldman Sachs",
        location=_place(p),
        url=f"{ORIGIN}/roles/{m.group(1)}",
        posted_at=str(p.get("lastPostedDate") or ""),
        description=clean_html(p.get("descriptionHtml")),
    )


class GoldmanSachs(Vendor):
    name = "goldmansachs"
    label = "Goldman Sachs"
    example = "goldmansachs"
    hint = (
        "There is one board for all of Goldman Sachs's postings: use "
        "goldmansachs."
    )
    public_url_tpl = "https://higher.gs.com/results"
    cdx_queries = (("higher.gs.com/roles/", "prefix"),)

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return (
            "goldmansachs" if host in HOSTS and POSTING.search(url) else None
        )

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "goldmansachs":
            raise ValueError(
                f"{slug!r} is not a valid Goldman Sachs board. {self.hint}"
            )
        return "goldmansachs"

    def fetch(self, board, previous=None):
        jobs, seen = [], set()
        for page in range(MAX_PAGES):
            body = {
                "operationName": "GetRoles",
                "variables": {
                    "searchQueryInput": {
                        "page": {"pageSize": PAGE, "pageNumber": page},
                        "sort": {
                            "sortStrategy": "POSTED_DATE",
                            "sortOrder": "DESC",
                        },
                        "filters": [],
                        "experiences": ["EARLY_CAREER", "PROFESSIONAL"],
                        "searchTerm": "",
                    }
                },
                "query": QUERY,
            }
            r = http.post(API, json=body, retries=2, gate=GATE)
            r.raise_for_status()
            data = r.json() or {}
            res = (data.get("data") or {}).get("roleSearch")
            if data.get("errors") or not isinstance(res, dict):
                raise SoftBlocked(f"{board}: the gateway gave no roles")
            items = res.get("items") or []
            for p in items:
                job = to_job(self.name, board, p)
                if job and job.url not in seen:
                    seen.add(job.url)
                    jobs.append(job)
            if len(items) < PAGE or (page + 1) * PAGE >= (
                res.get("totalCount") or 0
            ):
                break
        if not jobs:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return jobs
