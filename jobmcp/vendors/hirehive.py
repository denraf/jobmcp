"""HireHive: https://<slug>.hirehive.com/api/v1/jobs is the public job feed
behind the hosted careers page, with each posting's full text."""

from __future__ import annotations

from datetime import datetime, timezone

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor


def _when(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), timezone.utc).strftime(
            "%Y-%m-%d"
        )
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


class HireHive(SubdomainVendor):
    name = "hirehive"
    label = "HireHive"
    example = "catalyx"
    hint = "It is the subdomain: <slug>.hirehive.com."
    public_url_tpl = "https://{board}.hirehive.com"
    base_domains = ("hirehive.com",)

    def fetch(self, board):
        out, page = [], 1
        while True:
            r = http.get(
                f"https://{board}.hirehive.com/api/v1/jobs",
                params={"limit": 100, "page": page},
            )
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            data = r.json() or {}
            for j in data.get("jobs", []):
                where = ", ".join(
                    x
                    for x in (
                        j.get("location"),
                        (j.get("country") or {}).get("name"),
                    )
                    if x
                )
                desc = j.get("description") or {}
                out.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(j.get("title") or "").strip(),
                        company=board,
                        location=where,
                        url=j.get("hostedUrl") or "",
                        posted_at=_when(j.get("publishedDate")),
                        description=clean_html(desc.get("html")),
                    )
                )
            nxt = data.get("nextPage")
            if not nxt or not data.get("jobs") or page > 50:
                return out
            page = int(nxt) if str(nxt).isdigit() else page + 1
