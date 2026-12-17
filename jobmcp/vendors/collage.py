"""Collage HR: https://api.collage.co/v1/positions/<slug> lists the open
positions of a company with their text; the hosted pages are
https://secure.collage.co/jobs/<slug>/<id>."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug

HOST = "secure.collage.co"


class Collage(Vendor):
    name = "collage"
    label = "Collage HR"
    example = "collage"
    hint = "It is in the careers URL: secure.collage.co/jobs/<slug>."
    public_url_tpl = "https://secure.collage.co/jobs/{board}"
    cdx_queries = ((HOST + "/jobs", "prefix"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST or len(segs) < 2 or segs[0].lower() != "jobs":
            return None
        return segs[1].lower() if valid_slug(segs[1]) else None

    def fetch(self, board):
        r = http.get(f"https://api.collage.co/v1/positions/{board}")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        out = []
        for p in r.json().get("positions") or []:
            url = (p.get("hostedUrl") or "").strip()
            if not url:
                continue
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(p.get("title") or "").strip(),
                    company=board,
                    location=(p.get("location") or "").strip(),
                    url=url,
                    posted_at=p.get("createdDate") or "",
                    description=clean_html(p.get("description")),
                )
            )
        return out
