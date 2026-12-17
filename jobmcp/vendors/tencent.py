"""Tencent: https://careers.tencent.com, as one board, "tencent".

The careers site's own public Query endpoint lists the open postings (with
their responsibilities) a hundred at a time."""

from __future__ import annotations

import re

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor

ORIGIN = "https://careers.tencent.com"
API = f"{ORIGIN}/tencentcareer/api/post/Query"
POSTING = re.compile(r"postId=(\d+)")
HOSTS = ("careers.tencent.com",)
PAGE = 100
MAX_PAGES = 60
MIN_INTERVAL = 1.0

GATE = http.Gate(
    "careers.tencent.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


class Tencent(Vendor):
    name = "tencent"
    heavy = True
    label = "Tencent"
    example = "tencent"
    hint = "There is one board for all of Tencent's postings: use tencent."
    public_url_tpl = "https://careers.tencent.com/en-us/search.html"
    cdx_queries = (("careers.tencent.com/en-us/jobdesc.html", "prefix"),)

    def board_from_url(self, url):
        host, segs, query = self.split(url)
        if (
            host in HOSTS
            and segs
            and segs[-1] == "jobdesc.html"
            and POSTING.search(query)
        ):
            return "tencent"
        return None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "tencent":
            raise ValueError(
                f"{slug!r} is not a valid Tencent board. {self.hint}"
            )
        return "tencent"

    def fetch(self, board, previous=None):
        listed, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            r = http.get(
                API,
                params={
                    "pageIndex": page,
                    "pageSize": PAGE,
                    "language": "en-us",
                    "area": "global",
                },
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            data = r.json() or {}
            body = data.get("Data")
            if data.get("Code") != 200 or not isinstance(body, dict):
                raise SoftBlocked(f"{board}: unexpected answer")
            posts = body.get("Posts") or []
            for p in posts:
                pid = str(p.get("PostId") or "")
                if not pid or pid in seen or p.get("IsValid") is False:
                    continue
                seen.add(pid)
                where = ", ".join(
                    x.strip()
                    for x in (p.get("LocationName"), p.get("CountryName"))
                    if x and x.strip()
                )
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(p.get("RecruitPostName") or "").strip(),
                        company="Tencent",
                        location=where,
                        url=f"{ORIGIN}/en-us/jobdesc.html?postId={pid}",
                        description=(p.get("Responsibility") or "").strip(),
                    )
                )
            if len(posts) < PAGE or page * PAGE >= (body.get("Count") or 0):
                break
        listed = [j for j in listed if j.title]
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return listed
