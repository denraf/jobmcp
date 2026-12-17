"""Meituan: https://zhaopin.meituan.com, as one board, "meituan".

The careers site lists its postings, text included, from a public JSON
endpoint (getJobList), fifty at a time. Nothing else is fetched per posting."""

from __future__ import annotations

import re

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor

ORIGIN = "https://zhaopin.meituan.com"
API = f"{ORIGIN}/api/official/job/getJobList"
POSTING = re.compile(r"jobUnionId=(\d+)")
HOSTS = ("zhaopin.meituan.com",)
PAGE = 50
MAX_PAGES = 120
MIN_INTERVAL = 1.0

GATE = http.Gate(
    "zhaopin.meituan.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _places(p: dict) -> str:
    names = []
    for c in p.get("cityList") or []:
        name = ((c or {}).get("name") or "").strip()
        if name and name not in names:
            names.append(name)
    return " / ".join(names)


def _text(p: dict) -> str:
    parts = [p.get("jobDuty"), p.get("jobRequirement"), p.get("highLight")]
    return "\n\n".join(s.strip() for s in parts if isinstance(s, str) and s)


class Meituan(Vendor):
    name = "meituan"
    heavy = True
    label = "Meituan"
    example = "meituan"
    hint = "There is one board for all of Meituan's postings: use meituan."
    public_url_tpl = "https://zhaopin.meituan.com/web/position"
    cdx_queries = (("zhaopin.meituan.com/web/position/detail", "prefix"),)

    def board_from_url(self, url):
        host, segs, query = self.split(url)
        if (
            host in HOSTS
            and segs[-2:] == ["position", "detail"]
            and POSTING.search(query)
        ):
            return "meituan"
        return None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "meituan":
            raise ValueError(
                f"{slug!r} is not a valid Meituan board. {self.hint}"
            )
        return "meituan"

    def fetch(self, board, previous=None):
        listed, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            r = http.post(
                API,
                json={
                    "page": {"pageNo": page, "pageSize": PAGE},
                    "jobShareType": "1",
                },
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            data = r.json() or {}
            if data.get("status") != 1 or not isinstance(
                data.get("data"), dict
            ):
                raise SoftBlocked(f"{board}: unexpected answer")
            body = data["data"]
            rows = body.get("list") or []
            for p in rows:
                pid = str(p.get("jobUnionId") or "")
                if not pid or pid in seen:
                    continue
                if p.get("jobStatus") not in (None, "000"):  # not open
                    continue
                seen.add(pid)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(p.get("name") or "").strip(),
                        company="Meituan",
                        location=_places(p),
                        url=f"{ORIGIN}/web/position/detail?jobUnionId={pid}",
                        description=_text(p),
                    )
                )
            total_pages = (body.get("page") or {}).get("totalPage") or 0
            if len(rows) < PAGE or page >= total_pages:
                break
        listed = [j for j in listed if j.title]
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return listed
