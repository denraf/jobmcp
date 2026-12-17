"""Bolt: https://bolt.eu/en/careers/positions, as one board, "bolt".

The positions page is a Next.js page: its postings travel inside the
`self.__next_f.push` flight stream as a `parsedJobs` array, so one request
lists them all (title, places, date and a short summary)."""

from __future__ import annotations

import json
import re
from urllib.parse import urljoin

from .. import http
from ..models import Job
from .base import BoardGone, SoftBlocked, Vendor

ORIGIN = "https://bolt.eu"
PAGE_URL = f"{ORIGIN}/en/careers/positions/"
POSTING = re.compile(
    r"^/[a-z]{2}(?:-[a-z]{2})?/careers/positions/"
    r"([0-9a-f]{8}-[0-9a-f-]{27})/?$",
    re.I,
)
PUSH = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
HOSTS = ("bolt.eu", "www.bolt.eu")
MIN_INTERVAL = 1.0

GATE = http.Gate(
    "bolt.eu",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def parse_jobs(html: str) -> list | None:
    """The parsedJobs array of the page, or None if it has none."""
    chunks = []
    for m in PUSH.finditer(html or ""):
        try:
            chunks.append(json.loads(m.group(1)))
        except ValueError:
            continue
    stream = "".join(chunks)
    i = stream.find('"parsedJobs":')
    if i < 0:
        return None
    start = stream.find("[", i)
    try:
        arr, _ = json.JSONDecoder().raw_decode(stream[start:])
    except ValueError:
        return None
    return arr if isinstance(arr, list) else None


def _place(locs) -> str:
    names = []
    for loc in locs or []:
        name = ", ".join(
            x.strip() for x in (loc.get("city"), loc.get("country")) if x
        )
        if name and name not in names:
            names.append(name)
    return " / ".join(names)


def _date(s) -> str:
    s = str(s or "")
    return s[2:] if s.startswith("$D") else s


class Bolt(Vendor):
    name = "bolt"
    label = "Bolt"
    example = "bolt"
    hint = "There is one board for all of Bolt's postings: use bolt."
    public_url_tpl = "https://bolt.eu/en/careers/positions/"
    cdx_queries = (("bolt.eu/en/careers/positions/", "prefix"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        path = "/" + "/".join(segs)
        return "bolt" if host in HOSTS and POSTING.match(path) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "bolt":
            raise ValueError(
                f"{slug!r} is not a valid Bolt board. {self.hint}"
            )
        return "bolt"

    def fetch(self, board, previous=None):
        r = http.get(PAGE_URL, retries=2, gate=GATE)
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        rows = parse_jobs(r.text)
        if rows is None:
            raise SoftBlocked(f"{board}: no postings in the page")
        listed, seen = [], set()
        for p in rows:
            if not isinstance(p, dict) or not p.get("id"):
                continue
            pid = str(p["id"])
            head, body = p.get("header") or {}, p.get("body") or {}
            title = (head.get("roleTitle") or "").strip()
            if pid in seen or not title:
                continue
            seen.add(pid)
            href = (body.get("applyLinkProps") or {}).get("href") or ""
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=title,
                    company="Bolt",
                    location=_place(head.get("locations")),
                    url=urljoin(
                        ORIGIN, href or f"/en/careers/positions/{pid}/"
                    ),
                    posted_at=_date(body.get("jobPostedDate")),
                    description=(body.get("description") or "").strip(),
                )
            )
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the page")
        return listed
