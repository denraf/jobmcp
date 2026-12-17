"""Polymer: https://jobs.polymer.co/<slug>. The careers page sits behind a
bot check, but the public API behind it does not: it lists the postings, 20
to a page, and each posting's own endpoint carries its text."""

from __future__ import annotations

import re

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug
from .detail import enrich

API = "https://api.polymer.co/v1/hire/organizations"
MAX_PAGES = 50
POSTING = re.compile(r"^https://jobs\.polymer\.co/([^/]+)/(\d+)")


def _detail(url: str) -> dict:
    """The text of one posting, from the API. {} when it cannot be read."""
    m = POSTING.match(url)
    if not m:
        return {}
    try:
        r = http.get(f"{API}/{m.group(1)}/jobs/{m.group(2)}", retries=2)
        if r.status_code != 200:
            return {}
        d = r.json() or {}
    except Exception:  # one posting failing is not a failed board
        return {}
    out = {
        "description": clean_html(d.get("description")),
        "location": d.get("display_location") or "",
        "posted_at": d.get("published_at") or "",
    }
    return {k: v for k, v in out.items() if v}


class Polymer(Vendor):
    name = "polymer"
    label = "Polymer"
    example = "eli"
    hint = "It is the first part of the careers URL: jobs.polymer.co/<slug>."
    public_url_tpl = "https://jobs.polymer.co/{board}"
    cdx_queries = (("jobs.polymer.co", "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != "jobs.polymer.co" or not segs or not valid_slug(segs[0]):
            return None
        return segs[0].lower()

    @staticmethod
    def _location(j: dict) -> str:
        where = j.get("display_location") or ", ".join(
            x for x in (j.get("city"), j.get("state_region")) if x
        )
        if (j.get("remoteness_pretty") or "").lower() == "remote":
            where = f"Remote {where}".strip()
        return where

    def fetch(self, board, previous=None):
        listed: list[Job] = []
        for page in range(1, MAX_PAGES + 1):
            r = http.get(f"{API}/{board}/jobs", params={"page": page})
            if r.status_code == 422:  # {"errors": {... "not found"}}
                raise BoardGone(board)
            r.raise_for_status()
            data = r.json() or {}
            for j in data.get("items") or []:
                url = j.get("job_post_url") or ""
                if not url:
                    continue
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(j.get("title") or "").strip(),
                        company=(j.get("organization_name") or "").strip()
                        or board,
                        location=self._location(j),
                        url=url,
                        posted_at=j.get("published_at") or "",
                    )
                )
            meta = data.get("meta") or {}
            if meta.get("is_last") is not False or not data.get("items"):
                break
        return enrich(listed, previous, _detail)
