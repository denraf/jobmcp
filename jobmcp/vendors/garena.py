"""Garena: https://careers.garena.com, as one board, "garena".

The careers site lists its open postings from a public JSON endpoint (all
offices at once) and serves each posting's text from another. Only postings
not seen before have their text fetched, so the board fills in over a few
syncs if it is large."""

from __future__ import annotations

import re

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor
from .detail import enrich

ORIGIN = "https://careers.garena.com"
LIST = f"{ORIGIN}/api/job/list"
DETAIL = f"{ORIGIN}/api/job/detail"
OFFICE = "global"
POSTING = re.compile(r"/careers/(J\d+)", re.I)
HOSTS = ("careers.garena.com",)
MIN_INTERVAL = 1.0
DETAIL_PER_RUN = 150
DETAIL_THREADS = 2

GATE = http.Gate(
    "careers.garena.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def posting_detail(url: str) -> dict:
    """Detail fetcher for `enrich`: the text of one posting. One that fails
    is skipped this run and tried again next time."""
    m = POSTING.search(url)
    if not m:
        return {}
    try:
        r = http.get(
            f"{DETAIL}/{m.group(1)}",
            params={"office": OFFICE},
            retries=2,
            gate=GATE,
        )
        if r.status_code != 200:
            return {}
        job = (r.json() or {}).get("job") or {}
        parts = [
            ("", job.get("job_description")),
            ("Requirements", job.get("job_requirements")),
        ]
        text = "\n\n".join(
            (f"{h}\n" if h else "") + clean_html(body)
            for h, body in parts
            if body
        )
        return {"description": text} if text else {}
    except Exception:
        return {}


class Garena(Vendor):
    name = "garena"
    heavy = True
    label = "Garena"
    example = "garena"
    hint = "There is one board for all of Garena's postings: use garena."
    public_url_tpl = "https://careers.garena.com/global/careers"
    cdx_queries = (("careers.garena.com/global/careers/", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        return "garena" if host in HOSTS and POSTING.search(url) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "garena":
            raise ValueError(
                f"{slug!r} is not a valid Garena board. {self.hint}"
            )
        return "garena"

    def fetch(self, board, previous=None):
        r = http.post(
            LIST,
            params={"office": OFFICE},
            json={},
            retries=2,
            gate=GATE,
        )
        r.raise_for_status()
        data = r.json() or {}
        if not isinstance(data.get("jobs"), list):
            raise SoftBlocked(f"{board}: unexpected answer")
        listed, seen = [], set()
        for p in data["jobs"]:
            pid = str(p.get("id") or "")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            places = (p.get("tags") or {}).get("location") or []
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(p.get("title") or "").strip(),
                    company="Garena",
                    location=" / ".join(dict.fromkeys(places)),
                    url=f"{ORIGIN}/{OFFICE}/careers/{pid}",
                )
            )
        listed = [j for j in listed if j.title]
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
