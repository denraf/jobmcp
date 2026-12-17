"""d.vinci: https://<tenant>.dvinci-hr.com/jobPublication/list.json lists
the published jobs with their full text."""

from __future__ import annotations

import re

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor

STYLE = re.compile(r"<style.*?</style>", re.S | re.I)
# the text fields of a publication, in reading order
SECTIONS = ("introduction", "tasks", "profile", "weOffer", "benefits")


class DVinci(SubdomainVendor):
    name = "dvinci"
    label = "d.vinci"
    example = "ofa"
    hint = "It is the subdomain: <slug>.dvinci-hr.com."
    public_url_tpl = "https://{board}.dvinci-hr.com/jobs"
    base_domains = ("dvinci-hr.com",)

    @staticmethod
    def _location(opening: dict) -> str:
        locs = [
            (loc or {}).get("name") for loc in opening.get("locations") or []
        ]
        where = ", ".join(dict.fromkeys(x for x in locs if x))
        return where or (opening.get("location") or "").strip()

    def fetch(self, board):
        r = http.get(f"https://{board}.dvinci-hr.com/jobPublication/list.json")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        try:
            rows = r.json()
        except ValueError:
            raise BoardGone(board) from None
        if not isinstance(rows, list):
            raise BoardGone(board)
        out = []
        for j in rows:
            url = j.get("jobPublicationURL")
            if not url:
                continue
            opening = j.get("jobOpening") or {}
            text = [
                clean_html(STYLE.sub("", j.get(k) or "")) for k in SECTIONS
            ]
            org = (opening.get("orgUnit") or {}).get("name")
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(
                        j.get("position") or j.get("pageTitle") or ""
                    ).strip(),
                    company=org or board,
                    location=self._location(opening),
                    url=url,
                    posted_at=str(j.get("startDate") or ""),
                    description="\n\n".join(t for t in text if t),
                )
            )
        return out
