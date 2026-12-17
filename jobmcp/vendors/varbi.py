"""Varbi: https://<tenant>.varbi.com/what:rssfeed/ is an RSS feed of the
open postings, each with its text."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor

# "Nya lediga jobb hos X" / "New jobs at X" / "Nye ledige stillinger hos X"
CHANNEL = re.compile(r"^.*?\b(?:hos|at|bei|ved|hos)\s+(.+)$", re.I | re.S)


class Varbi(SubdomainVendor):
    name = "varbi"
    label = "Varbi"
    example = "uu"
    hint = "It is the subdomain: <slug>.varbi.com."
    public_url_tpl = "https://{board}.varbi.com"
    base_domains = ("varbi.com",)

    def fetch(self, board):
        r = http.get(f"https://{board}.varbi.com/what:rssfeed/")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            raise BoardGone(board) from None  # an error page, not a feed
        company = board
        title = (root.findtext("channel/title") or "").strip()
        m = CHANNEL.match(title)
        if m and m.group(1).strip():
            company = m.group(1).strip()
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
                    company=company,
                    location="",
                    url=url,
                    posted_at=(item.findtext("pubDate") or "").strip(),
                    description=clean_html(item.findtext("description")),
                )
            )
        return out
