"""EPAM Careers: https://careers.epam.com, as one board, "epam".

EPAM's robots.txt closes /api to crawlers, so the job search service behind
the careers page is not used. The posting list is the sitemap EPAM publishes
(in its robots.txt), and each posting's own page carries its text as the JSON
Next.js renders into it. Only postings not seen before are fetched, a couple
of hundred per run, politely, so the board fills in over a few syncs."""

from __future__ import annotations

import gzip
import json
import os
import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor
from .detail import enrich

ORIGIN = "https://careers.epam.com"
SITEMAP = f"{ORIGIN}/sitemap.xml.gz"
LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
POSTING = re.compile(r"/en/vacancy/([a-z0-9-]*?)-?(blt[0-9a-z]+)_en", re.I)
NEXT_DATA = re.compile(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S | re.I)
HOSTS = ("careers.epam.com",)
SECTIONS = (
    ("about_the_project", "About the project"),
    ("responsibilities", "Responsibilities"),
    ("requirements", "Requirements"),
    ("nice_to_have", "Nice to have"),
    ("technologies", "Technologies"),
)
DETAIL_PER_RUN = 250
DETAIL_THREADS = 2
MIN_INTERVAL = float(os.environ.get("JOBMCP_EPAM_INTERVAL", "1.5"))

# One gate for the host: the sitemap and every posting page are spaced out
# together, and a 429 pauses all the threads at once.
GATE = http.Gate(
    "careers.epam.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _lines(v) -> str:
    if isinstance(v, str):
        return clean_html(v)
    if isinstance(v, list):
        return "\n".join(f"- {clean_html(str(x))}" for x in v if x)
    return ""


def _place(job: dict) -> str:
    names = []
    for c in job.get("city") or []:
        country = (c.get("country") or {}).get("name") or ""
        name = ", ".join(x for x in (c.get("name"), country) if x)
        if name and name not in names:
            names.append(name)
    if not names:
        for c in job.get("country") or []:
            if c.get("name") and c["name"] not in names:
                names.append(c["name"])
    where = " / ".join(names)
    if str(job.get("vacancy_type") or "").lower() == "remote":
        where = f"Remote {where}".strip()
    return where


def parse_posting(html: str, posting_id: str) -> dict:
    """The fields of one posting page, or {} if it is not that posting."""
    m = NEXT_DATA.search(html or "")
    if not m:
        return {}
    try:
        job = json.loads(m.group(1))["props"]["pageProps"]["job"]
    except (ValueError, KeyError, TypeError):
        return {}
    if not isinstance(job, dict) or str(job.get("uid")) != posting_id:
        return {}
    if job.get("is_expired"):
        return {}
    cat = job.get("category") or {}
    parts = [clean_html(job.get("description"))]
    for key, head in SECTIONS:
        body = _lines(cat.get(key))
        if body:
            parts.append(f"{head}\n{body}")
    out = {
        "title": unescape(str(job.get("name") or "")).strip(),
        "company": "EPAM",
        "location": _place(job),
        "posted_at": str(job.get("created_at") or ""),
        "description": "\n\n".join(p for p in parts if p),
    }
    return {k: v for k, v in out.items() if v}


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
        return parse_posting(r.text, m.group(2))
    except Exception:
        return {}


def _xml(r) -> str:
    raw = r.content or b""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


class Epam(Vendor):
    name = "epam"
    heavy = True
    label = "EPAM Careers"
    example = "epam"
    hint = "There is one board for all of EPAM's postings: use epam."
    public_url_tpl = "https://careers.epam.com/en/jobs"
    cdx_queries = (("careers.epam.com/en/vacancy/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "epam" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "epam":
            raise ValueError(
                f"{slug!r} is not a valid EPAM board. {self.hint}"
            )
        return "epam"

    def fetch(self, board, previous=None):
        r = http.get(SITEMAP, retries=2, gate=GATE)
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        previous = previous or {}
        listed, seen = [], set()
        for loc in LOC.findall(_xml(r)):
            m = POSTING.search(loc)
            if not m or m.group(2) in seen or "/vacancy/" not in loc:
                continue
            seen.add(m.group(2))
            url = ORIGIN + m.group(0)
            old = previous.get(url)
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    # stored under the real title (the page's); until the
                    # page is read only what is known is carried
                    title=old.title if old else m.group(1).replace("-", " "),
                    company=old.company if old else "EPAM",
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
        # a posting nobody has read yet has only a made-up title: leave it
        # out until its page has been fetched
        return [j for j in listed if j.description or j.url in previous]
