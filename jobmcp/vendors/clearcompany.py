"""ClearCompany: the hosted careers site https://apply.clearcompany.com/<slug>
names its site id in the page (`data-site-id`); the public careers API
https://careers-api.clearcompany.com/v1/<siteId> then lists the open
postings with their text, 100 to the page."""

from __future__ import annotations

import re

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor, valid_slug

APPLY = "apply.clearcompany.com"
SUFFIX = ".clearcompany.com"
SITE_ID = re.compile(r'data-site-id="([0-9a-fA-F-]{36})"')
MAX_PAGES = 100
NOT_BOARDS = {"careers-api", "careers-content", "offers", "app", "www"}


class ClearCompany(Vendor):
    name = "clearcompany"
    label = "ClearCompany"
    example = "shareourstrength"
    hint = "It is in the careers URL: apply.clearcompany.com/<slug>."
    public_url_tpl = "https://apply.clearcompany.com/{board}"
    cdx_queries = (
        (APPLY, "domain"),
        ("clearcompany.com/careers", "domain"),
    )

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host == APPLY:
            slug = segs[0] if segs else ""
        elif host.endswith(SUFFIX) and segs and segs[0] == "careers":
            slug = host[: -len(SUFFIX)]
            if "." in slug or slug in NOT_BOARDS:
                return None
        else:
            return None
        return slug.lower() if valid_slug(slug) else None

    @staticmethod
    def _location(p: dict) -> str:
        if p.get("location"):
            return str(p["location"]).strip()
        parts = []
        for loc in p.get("locations") or []:
            bits = [
                loc.get("city"),
                loc.get("subdivision"),
                loc.get("country"),
            ]
            parts.append(", ".join(b for b in bits if b))
        return " / ".join(dict.fromkeys(x for x in parts if x))

    def fetch(self, board):
        page = http.get(f"https://{APPLY}/{board}")
        if page.status_code in (404, 410):
            raise BoardGone(board)
        page.raise_for_status()
        m = SITE_ID.search(page.text or "")
        if not m:
            raise BoardGone(board)
        api = f"https://careers-api.clearcompany.com/v1/{m.group(1)}"
        out, seen = [], set()
        for index in range(MAX_PAGES):
            r = http.get(api, params={"pageIndex": index})
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            data = r.json()
            rows = data.get("results") or []
            for p in rows:
                url = (p.get("applyLink") or "").strip().removesuffix("/apply")
                if not url or url in seen:
                    continue
                seen.add(url)
                out.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(p.get("positionTitle") or "").strip(),
                        company=board,
                        location=self._location(p),
                        url=url,
                        description=clean_html(p.get("description")),
                    )
                )
            total = data.get("totalCount")
            if not rows or (isinstance(total, int) and len(seen) >= total):
                break
        else:
            raise SoftBlocked(f"{board}: no end to the listing")
        return out
