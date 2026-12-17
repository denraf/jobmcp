"""Amazon Jobs: https://www.amazon.jobs, as one board, "amazon".

amazon.jobs/en/search.json lists the postings a hundred at a time with their
full text, but never gives past the 10,000th result of one search. Amazon has
more than that (the US alone), so the list is read country by country, and a
country that is still too big is split by business category."""

from __future__ import annotations

import os
import re
from datetime import datetime

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor

ORIGIN = "https://www.amazon.jobs"
API = f"{ORIGIN}/en/search.json"
PAGE = 100  # the most the API gives at once
WINDOW = 10_000  # the API refuses anything past this many results
MAX_PAGES = 300  # requests for postings per run, over all the slices
POSTING = re.compile(r"/jobs/(\d+)")
HOSTS = ("www.amazon.jobs", "amazon.jobs")
MIN_INTERVAL = float(os.environ.get("JOBMCP_AMAZON_INTERVAL", "1.0"))

GATE = http.Gate(
    "amazon.jobs",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _iso(s) -> str:
    try:
        return datetime.strptime(str(s), "%B %d, %Y").date().isoformat()
    except ValueError:
        return ""


def _facet(data: dict, name: str) -> list[tuple[str, int]]:
    """[(value, count)] of one facet of an answer, biggest first."""
    out = []
    for item in (data.get("facets") or {}).get(f"{name}_facet") or []:
        for value, n in item.items():
            out.append((value, int(n)))
    return out


def _text(p: dict) -> str:
    parts = [("", p.get("description"))]
    parts.append(("Basic qualifications", p.get("basic_qualifications")))
    parts.append(
        ("Preferred qualifications", p.get("preferred_qualifications"))
    )
    return "\n\n".join(
        (f"{h}\n" if h else "") + clean_html(body) for h, body in parts if body
    )


def _job(vendor: str, board: str, p: dict) -> Job | None:
    path = p.get("job_path") or ""
    title = (p.get("title") or "").strip()
    if not POSTING.search(path) or not title:
        return None
    return Job(
        vendor=vendor,
        board=board,
        title=title,
        company="Amazon",
        location=p.get("normalized_location") or p.get("location") or "",
        url=f"{ORIGIN}{path}",
        posted_at=_iso(p.get("posted_date")),
        description=_text(p),
    )


class Amazon(Vendor):
    name = "amazon"
    heavy = True
    label = "Amazon Jobs"
    example = "amazon"
    hint = "There is one board for all of Amazon's postings: use amazon."
    public_url_tpl = "https://www.amazon.jobs/en/search"
    cdx_queries = (("www.amazon.jobs/en/jobs/", "prefix"),)

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "amazon" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "amazon":
            raise ValueError(
                f"{slug!r} is not a valid Amazon board. {self.hint}"
            )
        return "amazon"

    def _get(self, params: dict) -> dict:
        r = http.get(API, params=params, retries=2, gate=GATE)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or data.get("error"):
            raise SoftBlocked(f"amazon: unexpected answer {data!r:.100}")
        return data

    def _slices(self) -> list[dict]:
        """Searches that each stay under the API's window."""
        data = self._get(
            {"result_limit": 1, "facets[]": "normalized_country_code"}
        )
        slices = []
        for country, n in _facet(data, "normalized_country_code"):
            base = {"normalized_country_code[]": country}
            if n < WINDOW:
                slices.append({**base, "_n": n})
                continue
            d = self._get(
                {**base, "result_limit": 1, "facets[]": "business_category"}
            )
            for cat, m in _facet(d, "business_category"):
                slices.append(
                    {**base, "business_category[]": cat, "_n": min(m, WINDOW)}
                )
        return slices

    def fetch(self, board, previous=None):
        slices = self._slices()
        if not slices:
            raise SoftBlocked(f"{board}: no countries in the answer")
        jobs, seen, pages = [], set(), 0
        for sl in slices:
            want = sl.pop("_n")
            for offset in range(0, min(want, WINDOW), PAGE):
                if pages >= MAX_PAGES:
                    # a partial list would close every posting not reached
                    raise SoftBlocked(f"{board}: more than {MAX_PAGES} pages")
                pages += 1
                data = self._get(
                    {
                        **sl,
                        "result_limit": PAGE,
                        "offset": offset,
                        "sort": "recent",
                    }
                )
                rows = data.get("jobs") or []
                for p in rows:
                    job = _job(self.name, board, p)
                    if job and job.url not in seen:
                        seen.add(job.url)
                        jobs.append(job)
                if len(rows) < PAGE:
                    break
        if not jobs:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return jobs
