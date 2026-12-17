"""HiringThing: https://<slug>.hiringthing.com lists the open postings with
a snippet; each posting page carries its text as JSON-LD."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urljoin, urlsplit

from .. import http
from ..models import Job
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import enrich, page_detail, text

CARD = re.compile(
    r"<div[^>]*class=[\"']job-container[\"'][^>]*>(.*?)"
    r"(?=<div[^>]*class=[\"']job-container[\"']|</section|$)",
    re.S | re.I,
)
LINK = re.compile(r"href=[\"'](/job/\d+[^\"']*)[\"']", re.I)
TITLE = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S | re.I)
WHERE = re.compile(
    r"<div[^>]*class=[\"']job-location[\"'][^>]*>(.*?)</div>", re.S | re.I
)
SITE = re.compile(r"<title>\s*(.*?)\s+Career Opportunities", re.S | re.I)


class HiringThing(SubdomainVendor):
    name = "hiringthing"
    label = "HiringThing"
    example = "portlandrescuemission"
    hint = "It is the subdomain: <slug>.hiringthing.com."
    public_url_tpl = "https://{board}.hiringthing.com"
    base_domains = ("hiringthing.com",)
    uses_previous = True

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str]]:
        seen, out = set(), []
        for card in CARD.findall(html):
            link, title = LINK.search(card), TITLE.search(card)
            if not link or not title:
                continue
            url = urljoin(base, unescape(link.group(1)).split("?")[0])
            if url in seen:
                continue
            seen.add(url)
            where = WHERE.search(card)
            out.append(
                (
                    url,
                    text(title.group(1)),
                    text(where.group(1)) if where else "",
                )
            )
        return out

    def fetch(self, board, previous=None):
        base = f"https://{board}.hiringthing.com/"
        r = http.get(base)
        final = urlsplit(getattr(r, "url", "") or base).hostname or ""
        if r.status_code in (404, 410) or not final.startswith(board + "."):
            # unknown tenants are sent on to www.hiringthing.com
            raise BoardGone(board)
        r.raise_for_status()
        rows = self.parse_list(r.text, base)
        if not rows and "job-container" not in r.text:
            if "careers-page-header" not in r.text:
                raise SoftBlocked(f"{board}: not a HiringThing careers page")
        m = SITE.search(r.text)
        company = text(m.group(1)) if m else board
        jobs = [
            Job(
                vendor=self.name,
                board=board,
                title=title,
                company=company or board,
                location=where,
                url=url,
            )
            for url, title, where in rows
        ]
        return enrich(jobs, previous, page_detail)
