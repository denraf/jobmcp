"""Meta Careers: https://www.metacareers.com, as one board, "meta".

The posting list is the sitemap Meta publishes in its robots.txt, and each
posting's own page (not disallowed there) carries its text as JSON-LD. Only
postings not seen before are fetched, a few hundred per run, politely, so the
board fills in over a few syncs.

Meta's robots.txt also says that collecting data from its sites by automated
means needs its written permission. Get that before running this against
metacareers.com in production."""

from __future__ import annotations

import re
from html import unescape

from .. import config, http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor
from .detail import enrich, json_ld_posting

SITEMAP = "https://www.metacareers.com/jobsearch/sitemap.xml"
BASE = "https://www.metacareers.com/profile/job_details"
LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
POSTING = re.compile(r"/(?:profile/job_details|jobs)/(\d{6,})")
HOSTS = ("www.metacareers.com", "metacareers.com")
DETAIL_PER_RUN = 300
DETAIL_THREADS = 2

# One gate for the host: the sitemap and every posting page are spaced out
# together, and a 429 pauses all the threads at once.
GATE = http.Gate(
    "metacareers.com",
    min_interval=config.META_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _bullets(s: str | None) -> str:
    """Meta runs a list's items together, separated by &nbsp;."""
    items = [clean_html(x).strip() for x in re.split(r"&nbsp;| ", s or "")]
    return "\n".join("- " + i for i in items if i)


def parse_posting(html: str) -> dict:
    """The fields of one posting page, or {} if it carries none."""
    it = json_ld_posting(html)
    if not it:
        return {}
    places = []
    locs = it.get("jobLocation") or []
    for loc in [locs] if isinstance(locs, dict) else locs:
        name = unescape(str((loc or {}).get("name") or "")).strip()
        if name and name not in places:
            places.append(name)
    org = it.get("hiringOrganization")
    parts = [
        clean_html(it.get("description")),
        ("Responsibilities\n" + _bullets(it.get("responsibilities")))
        if it.get("responsibilities")
        else "",
        ("Qualifications\n" + _bullets(it.get("qualifications")))
        if it.get("qualifications")
        else "",
    ]
    out = {
        "title": unescape(str(it.get("title") or "")).strip(),
        "company": (org.get("name") if isinstance(org, dict) else "") or "",
        "location": " / ".join(places),
        "posted_at": str(it.get("datePosted") or ""),
        "description": "\n\n".join(p for p in parts if p.strip()),
    }
    return {k: v for k, v in out.items() if v}


def posting_detail(url: str) -> dict:
    """Detail fetcher for `enrich`: one posting page. A page that fails is
    skipped this run and tried again next time."""
    try:
        r = http.get(url, retries=2, gate=GATE)
        return parse_posting(r.text) if r.status_code == 200 else {}
    except Exception:
        return {}


class Meta(Vendor):
    name = "meta"
    label = "Meta Careers"
    example = "meta"
    hint = "There is one board for all of Meta's postings: use meta."
    public_url_tpl = "https://www.metacareers.com/jobs"
    cdx_queries = (
        ("www.metacareers.com/profile/job_details/", "prefix"),
        ("www.metacareers.com/jobs/", "prefix"),
    )
    uses_previous = True

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "meta" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "meta":
            raise ValueError(
                f"{slug!r} is not a valid Meta board. {self.hint}"
            )
        return "meta"

    def fetch(self, board, previous=None):
        r = http.get(SITEMAP, retries=2, gate=GATE)
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        previous = previous or {}
        listed, seen = [], set()
        for loc in LOC.findall(r.text):
            m = POSTING.search(loc)
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            url = f"{BASE}/{m.group(1)}/"
            old = previous.get(url)
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=old.title if old else "",
                    company=old.company if old else "Meta",
                    location=old.location if old else "",
                    url=url,
                    posted_at=old.posted_at if old else "",
                    description=old.description if old else "",
                )
            )
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the sitemap")
        listed = enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
        # a posting nobody has read yet has no title: leave it out until its
        # page has been fetched, so it is stored once, under its real title
        return [j for j in listed if j.title]
