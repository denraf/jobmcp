"""Netflix: https://explore.jobs.netflix.net/careers, as one board, "netflix".

Netflix runs Eightfold on its own domain. Its newer search API is switched off
there, but the older /api/apply/v2/jobs (which Netflix's robots.txt allows)
lists the postings ten at a time and /api/apply/v2/jobs/<id> returns the text
of one. Only postings not seen before have their text fetched, a couple of
hundred per run, so the board fills in over a few syncs."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from .. import config, http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor
from .detail import enrich

ORIGIN = "https://explore.jobs.netflix.net"
DOMAIN = "netflix.com"
API = f"{ORIGIN}/api/apply/v2/jobs"
PAGE = 10  # the most the API gives at once
MAX_PAGES = 200
POSTING = re.compile(r"/(?:careers/job|jobs)/(\d{6,})")
HOSTS = ("explore.jobs.netflix.net", "jobs.netflix.com")
DETAIL_PER_RUN = 200
DETAIL_THREADS = 2

# One gate for the host: the list pages and the posting texts are spaced out
# together, and a 429 pauses all the threads at once.
GATE = http.Gate(
    "explore.jobs.netflix.net",
    min_interval=config.NETFLIX_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _iso(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _place(p: dict) -> str:
    """'Los Gatos,California,United States of America' reads better with
    spaces; several places are separated by ' / '."""
    names = []
    for loc in p.get("locations") or [p.get("location") or ""]:
        name = ", ".join(x.strip() for x in loc.split(",") if x.strip())
        if name and name not in names:
            names.append(name)
    where = " / ".join(names)
    if p.get("work_location_option") == "remote":
        where = f"Remote {where}".strip()
    return where


def posting_detail(url: str) -> dict:
    """Detail fetcher for `enrich`: the text of one posting. One that fails
    is skipped this run and tried again next time."""
    m = POSTING.search(url)
    if not m:
        return {}
    try:
        r = http.get(
            f"{API}/{m.group(1)}",
            params={"domain": DOMAIN},
            retries=2,
            gate=GATE,
        )
        if r.status_code != 200:
            return {}
        return {
            "description": clean_html((r.json() or {}).get("job_description"))
        }
    except Exception:
        return {}


class Netflix(Vendor):
    name = "netflix"
    label = "Netflix"
    example = "netflix"
    hint = "There is one board for all of Netflix's postings: use netflix."
    public_url_tpl = "https://explore.jobs.netflix.net/careers"
    cdx_queries = (
        ("explore.jobs.netflix.net/careers/job/", "prefix"),
        ("jobs.netflix.com/jobs/", "prefix"),
    )
    uses_previous = True

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "netflix" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "netflix":
            raise ValueError(
                f"{slug!r} is not a valid Netflix board. {self.hint}"
            )
        return "netflix"

    def fetch(self, board, previous=None):
        listed, seen, total = [], set(), None
        for page in range(MAX_PAGES):
            r = http.get(
                API,
                params={"domain": DOMAIN, "start": page * PAGE, "num": PAGE},
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            data = r.json() or {}
            positions = data.get("positions") or []
            total = data.get("count", total)
            for p in positions:
                pid = p.get("id")
                if not pid or str(pid) in seen:
                    continue
                seen.add(str(pid))
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(
                            p.get("posting_name") or p.get("name") or ""
                        ).strip(),
                        company="Netflix",
                        location=_place(p),
                        url=f"{ORIGIN}/careers/job/{pid}",
                        posted_at=_iso(p.get("t_create")),
                    )
                )
            if len(positions) < PAGE or (page + 1) * PAGE >= (total or 0):
                break
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
