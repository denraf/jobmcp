"""Traffit: https://<slug>.traffit.com/public/an/list/ answers with the open
postings as JSON, each with its text. It is paged with limit/offset."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor

PAGE = 100
MAX_PAGES = 30
NOT_BOARDS = {"www", "api", "app", "support", "career", "help"}
# the text fields of a posting, in reading order
SECTIONS = ("description", "responsibilities", "requirements", "benefits")


class Traffit(SubdomainVendor):
    name = "traffit"
    label = "Traffit"
    example = "sfsinternational"
    hint = "It is the subdomain: <slug>.traffit.com."
    public_url_tpl = "https://{board}.traffit.com"
    base_domains = ("traffit.com",)

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    @staticmethod
    def _where(item: dict) -> str:
        parts = []
        for loc in item.get("locations") or []:
            bits = [
                loc.get("locality"),
                loc.get("region1"),
                loc.get("country"),
            ]
            parts.append(", ".join(dict.fromkeys(b for b in bits if b)))
        if not parts and isinstance(item.get("geolocation"), str):
            try:
                g = json.loads(item["geolocation"])
            except ValueError:
                g = {}
            bits = [g.get("locality"), g.get("region1"), g.get("country")]
            parts.append(", ".join(dict.fromkeys(b for b in bits if b)))
        return " / ".join(dict.fromkeys(p for p in parts if p))

    @staticmethod
    def _date(ts) -> str:
        try:
            return datetime.fromtimestamp(int(ts), timezone.utc).strftime(
                "%Y-%m-%d"
            )
        except (TypeError, ValueError, OverflowError, OSError):
            return ""

    def fetch(self, board):
        origin = f"https://{board}.traffit.com"
        out, seen = [], set()
        for page in range(MAX_PAGES):
            r = http.get(
                f"{origin}/public/an/list/",
                params={"limit": PAGE, "offset": page * PAGE},
                retries=1,
            )
            # an unknown tenant answers 503 with an HTML "account does not
            # exist" page (or 200 with HTML)
            html = "html" in (r.headers.get("content-type") or "").lower()
            if r.status_code in (404, 410) or (r.status_code == 503 and html):
                raise BoardGone(board)
            r.raise_for_status()
            try:
                data = r.json()
            except ValueError:
                # an unknown tenant answers 200 with an HTML page
                raise BoardGone(board) from None
            items = data.get("items") or []
            fresh = [i for i in items if i.get("url") not in seen]
            for it in fresh:
                seen.add(it.get("url"))
                body = "\n\n".join(
                    b for b in (clean_html(it.get(s)) for s in SECTIONS) if b
                )
                out.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(
                            it.get("title") or it.get("name") or ""
                        ).strip(),
                        company=board,
                        location=self._where(it),
                        url=it.get("url") or "",
                        posted_at=self._date(it.get("validStart")),
                        description=body,
                    )
                )
            if not fresh or len(out) >= int(data.get("count") or 0):
                break
        return out
