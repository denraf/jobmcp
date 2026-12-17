"""HigherMe: https://app.higherme.com/careers/<brand> is a single-page app
over a public JSON API. api.higherme.com/classic/jobs lists every posting of
every brand with its full text; the `filters[brand.id]` parameter narrows it
to one brand (the page the app itself requests)."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug

API = "https://api.higherme.com/classic"
PAGE = 100


class HigherMe(Vendor):
    name = "higherme"
    label = "HigherMe"
    example = "amorino"
    hint = "It is the brand in app.higherme.com/careers/<brand>."
    public_url_tpl = "https://app.higherme.com/careers/{board}"
    cdx_queries = (("app.higherme.com/careers/*", "prefix"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != "app.higherme.com" or len(segs) < 2:
            return None
        if segs[0] != "careers" or not valid_slug(segs[1]):
            return None
        if segs[1] in ("jobs", "applications"):
            return None
        return segs[1].lower()

    @staticmethod
    def _pay(salary: dict | None) -> str:
        salary = salary or {}
        lo, hi = salary.get("min"), salary.get("max")
        if not lo and not hi:
            return ""
        span = f"{lo}-{hi}" if lo and hi and lo != hi else str(lo or hi)
        return f"Pay: {span} {salary.get('type') or ''}".strip()

    def _job(self, board: str, brand: str, row: dict) -> Job | None:
        a = row.get("attributes") or {}
        if a.get("status") not in (None, "published"):
            return None
        loc = (row.get("relations") or {}).get("location") or {}
        la = loc.get("attributes") or {}
        where = la.get("formatted") or la.get("nickname") or ""
        desc = clean_html(a.get("summary") or a.get("about"))
        pay = self._pay(a.get("salary"))
        if pay and pay not in desc:
            desc = f"{desc}\n\n{pay}".strip()
        return Job(
            vendor=self.name,
            board=board,
            title=(a.get("title") or "").strip(),
            company=brand or board,
            location=where,
            url=f"https://app.higherme.com/careers/{board}/{row['id']}",
            posted_at="",
            description=desc,
        )

    def fetch(self, board):
        b = http.get(f"{API}/brands/{board}")
        if b.status_code in (400, 404, 410):
            raise BoardGone(board)
        b.raise_for_status()
        brand = ((b.json() or {}).get("data") or {}).get("attributes") or {}
        brand = brand.get("name") or board
        out, page = [], 1
        while True:
            r = http.get(
                f"{API}/jobs",
                params={
                    "filters[brand.id]": board,
                    "includes": "location",
                    "limit": PAGE,
                    "page": page,
                },
            )
            r.raise_for_status()
            data = r.json() or {}
            for row in data.get("data", []):
                j = self._job(board, brand, row)
                if j:
                    out.append(j)
            meta = data.get("meta") or {}
            last = meta.get("last_page") or 1
            if page >= last or not data.get("data"):
                return out
            page += 1
