"""Velora HR: https://<tenant>.career.velorahr.com/<tenant>-<siteId> is a
React page over https://api.velorahr.com/api/public/career-site/<siteId>/offers,
which lists the open offers with their text."""

from __future__ import annotations

import re

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor

BOARD = re.compile(r"^([a-z0-9][a-z0-9-]*)-(\d+)$")
HOST = re.compile(r"^([a-z0-9-]+)\.career\.velorahr\.com$")


class VeloraHR(Vendor):
    name = "velorahr"
    label = "Velora HR"
    example = "ocn-285"
    hint = (
        "It is the first part of the careers URL path, with the site number: "
        "<tenant>.career.velorahr.com/<tenant>-<number>."
    )
    cdx_queries = (("career.velorahr.com", "domain"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if not HOST.match(host) or not segs:
            return None
        return segs[0].lower() if BOARD.match(segs[0].lower()) else None

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/").lower()
        if not BOARD.match(s):
            raise ValueError(
                f"{slug!r} is not a valid velorahr board. {self.hint}"
            )
        return s

    def public_url(self, board):
        m = BOARD.match(board)
        tenant = m.group(1) if m else board
        return f"https://{tenant}.career.velorahr.com/{board}"

    @staticmethod
    def _where(j: dict) -> str:
        parts = [j.get("city"), j.get("province"), j.get("country")]
        where = ", ".join(dict.fromkeys(p for p in parts if p))
        if str(j.get("work_mode") or "").lower() == "remote":
            where = f"Remote {where}".strip()
        return where

    def fetch(self, board):
        m = BOARD.match(board)
        if not m:
            raise BoardGone(board)
        tenant, site = m.groups()
        r = http.get(
            f"https://api.velorahr.com/api/public/career-site/{site}/offers"
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        out = []
        for j in (r.json() or {}).get("data") or []:
            url = j.get("offer_url") or ""
            if not url:
                continue
            body = [clean_html(j.get("description_html"))]
            body.append(clean_html(j.get("requirements_html")))
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(
                        j.get("title") or j.get("clean_title") or ""
                    ).strip(),
                    company=tenant,
                    location=self._where(j),
                    url=url,
                    posted_at=str(j.get("created_at") or ""),
                    description="\n\n".join(b for b in body if b),
                )
            )
        return out
