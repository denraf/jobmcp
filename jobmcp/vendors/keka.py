"""Keka: https://<slug>.keka.com/careers is a shell that names the
company's id; /careers/api/embedjobs/default/active/<id> lists the open
postings with their full text."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import text

NOT_BOARDS = {"www", "app", "api", "cdn", "id", "login", "accounts"}
COMPANY_ID = re.compile(r"/ats/documents/([0-9a-fA-F-]{36})/")
TITLE = re.compile(r"<title>\s*(?:Careers at\s+)?(.*?)\s*</title>", re.S)


class Keka(SubdomainVendor):
    name = "keka"
    label = "Keka"
    example = "jupiter"
    hint = "It is the subdomain: <slug>.keka.com/careers."
    public_url_tpl = "https://{board}.keka.com/careers"
    base_domains = ("keka.com",)

    def board_from_url(self, url):
        board = super().board_from_url(url)
        if board in NOT_BOARDS:
            return None
        _, segs, _ = self.split(url)
        return board if board and segs[:1] == ["careers"] else None

    @staticmethod
    def location(j: dict) -> str:
        parts = []
        for loc in j.get("jobLocations") or []:
            bits = [loc.get("city"), loc.get("state"), loc.get("countryName")]
            parts.append(", ".join(b for b in bits if b) or loc.get("name"))
        return " / ".join(dict.fromkeys(p for p in parts if p))

    def fetch(self, board):
        base = f"https://{board}.keka.com"
        r = http.get(f"{base}/careers")
        if r.status_code in (404, 410) or "Invalid Tenant" in r.text:
            raise BoardGone(board)
        r.raise_for_status()
        cid = COMPANY_ID.search(r.text)
        if not cid:
            raise SoftBlocked(f"{board}: not a Keka careers page")
        title = TITLE.search(r.text)
        company = text(title.group(1)) if title else ""
        r = http.get(f"{base}/careers/api/embedjobs/default/active/{cid[1]}")
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, list):
            raise SoftBlocked(f"{board}: unexpected Keka job list")
        return [
            Job(
                vendor=self.name,
                board=board,
                title=unescape(j.get("title") or "").strip(),
                company=company or board,
                location=self.location(j),
                url=f"{base}/careers/jobdetails/{j['id']}",
                posted_at=j.get("publishedOn") or "",
                description=clean_html(j.get("description")),
            )
            for j in data
            if j.get("id")
        ]
