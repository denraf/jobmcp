"""HR Manager (Talentech): https://candidate.hr-manager.net/vacancies/
list.aspx?customer=<alias> is the portal; its RSS feed on api.hr-manager.net
lists the open positions with their text."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, urlsplit

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug

PORTAL = "candidate.hr-manager.net"
API = "api.hr-manager.net"
SEG = re.compile(r"^JobPortal\.svc$", re.I)


class HRManager(Vendor):
    name = "hrmanager"
    label = "HR Manager"
    example = "skov"
    hint = (
        "It is the customer in the careers URL: "
        "candidate.hr-manager.net/vacancies/list.aspx?customer=<alias>."
    )
    public_url_tpl = (
        "https://candidate.hr-manager.net/vacancies/list.aspx?customer={board}"
    )
    cdx_queries = (("candidate.hr-manager.net", "domain"),)

    def board_from_url(self, url):
        u = urlsplit(url)
        host = (u.hostname or "").lower()
        if host == PORTAL:
            q = {k.lower(): v for k, v in parse_qs(u.query).items()}
            alias = (q.get("customer") or [""])[0].strip().lower()
        elif host == API:
            segs = [s for s in u.path.split("/") if s]
            ok = len(segs) > 1 and SEG.match(segs[0])
            alias = segs[1].lower() if ok else ""
        else:
            return None
        return alias if valid_slug(alias) else None

    def fetch(self, board):
        r = http.get(
            f"https://{API}/JobPortal.svc/{board}/PositionList/rss/",
            params={"incads": "true"},
        )
        if r.status_code in (400, 404, 410):  # 400: no such customer
            raise BoardGone(board)
        r.raise_for_status()
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            raise BoardGone(board) from None
        out = []
        for item in root.iter("item"):
            url = (item.findtext("link") or "").strip()
            if not url:
                continue
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(item.findtext("title") or "").strip(),
                    company=board,
                    location="",
                    url=url,
                    posted_at=(item.findtext("pubDate") or "").strip(),
                    description=clean_html(item.findtext("description")),
                )
            )
        return out
