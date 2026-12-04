"""Google Careers: every posting at Google and its other companies (DeepMind,
Waymo, Wing, YouTube, ...) as one board, "google".

Google's robots.txt closes the paged search results to crawlers but leaves the
postings themselves, and publishes a sitemap of them. So the posting list comes
from that sitemap and each posting's own page supplies its text (a JSON blob in
the page). Only postings not seen before are fetched, a few hundred per run,
politely, so the board fills in over a few syncs."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from .. import config, http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor
from .detail import enrich

SITEMAP = "https://www.google.com/about/careers/applications/jobs/sitemap.xml"
BASE = "https://www.google.com/about/careers/applications/jobs/results"
LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
POSTING = re.compile(r"/jobs/results/(\d+)-([a-z0-9-]*)", re.I)
DATA = re.compile(
    r"AF_initDataCallback\(\{key: 'ds:\d+', hash: '[^']*', data:(.*?), "
    r"sideChannel: \{\}\}\);</script>",
    re.S,
)
HOSTS = ("www.google.com", "careers.google.com", "google.com")
DETAIL_PER_RUN = 400
DETAIL_THREADS = 2

# One gate for the host: the sitemap and every posting page are spaced out
# together, and a 429 pauses all the threads at once.
GATE = http.Gate(
    "google careers",
    min_interval=config.GOOGLE_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _at(rec, i):
    """rec[i][1], the HTML Google puts second in its [null, html] pairs."""
    try:
        return (rec[i] or [None, ""])[1] or ""
    except (IndexError, TypeError):
        return ""


def parse_posting(html: str, posting_id: str) -> dict:
    """The fields of one posting page, or {} if it is not that posting."""
    for m in DATA.finditer(html or ""):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        rec = data[0] if isinstance(data, list) and data else None
        if (
            not isinstance(rec, list)
            or not rec
            or str(rec[0]) != posting_id
            or len(rec) < 13
        ):
            continue
        places = []
        for loc in rec[9] or []:
            if loc and loc[0] and loc[0] not in places:
                places.append(loc[0])
        parts = [
            ("About the job", _at(rec, 10)),
            ("Responsibilities", _at(rec, 3)),
            ("", _at(rec, 4)),  # carries its own Minimum/Preferred headings
        ]
        text = "\n\n".join(
            (f"{h}\n" if h else "") + clean_html(body)
            for h, body in parts
            if body
        )
        out = {
            "title": (rec[1] or "").strip(),
            "company": (rec[7] or "").strip(),
            "location": " / ".join(places),
            "description": text,
        }
        try:
            when = datetime.fromtimestamp(int(rec[12][0]), timezone.utc)
            out["posted_at"] = when.isoformat()
        except (TypeError, ValueError, IndexError, OverflowError):
            pass
        return {k: v for k, v in out.items() if v}
    return {}


def posting_detail(url: str) -> dict:
    """Detail fetcher for `enrich`: one posting page. A page that fails is
    skipped this run and tried again next time."""
    m = POSTING.search(url)
    if not m:
        return {}
    try:
        r = http.get(url, retries=2, gate=GATE)
        if r.status_code != 200:
            return {}
        return parse_posting(r.text, m.group(1))
    except Exception:
        return {}


class Google(Vendor):
    name = "google"
    label = "Google Careers"
    example = "google"
    hint = (
        "There is one board for all of Google's postings, including "
        "DeepMind, Waymo and YouTube: use google."
    )
    public_url_tpl = (
        "https://www.google.com/about/careers/applications/jobs/results"
    )
    cdx_queries = (
        ("www.google.com/about/careers/applications/jobs/results/", "prefix"),
        ("careers.google.com/jobs/results/", "prefix"),
    )
    uses_previous = True

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        if host in HOSTS and POSTING.search(url):
            return "google"
        return None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "google":
            raise ValueError(
                f"{slug!r} is not a valid Google board. {self.hint}"
            )
        return "google"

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
            url = f"{BASE}/{m.group(1)}-{m.group(2).lower()}"
            old = previous.get(url)
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    # a posting is stored under its real title (the page's);
                    # until the page is read only what is known is carried
                    title=old.title if old else m.group(2).replace("-", " "),
                    company=old.company if old else "Google",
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
        # a posting nobody has read yet has only a made-up title: leave it out
        # until its page has been fetched, so it is stored once, under its
        # real title
        return [j for j in listed if j.description or j.url in previous]
