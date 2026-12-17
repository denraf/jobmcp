"""Factorial: https://<tenant>.factorialhr.com is a server-rendered careers
page (it redirects to the tenant's own domain: factorial.com,
factorialhr.pt, ...). It lists the postings, grouped by office; the text is
on each posting's page."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug
from .detail import div_inner, enrich, text

DOMAINS = (
    "factorialhr.com",
    "factorial.com",
    "factorialhr.pt",
    "factorialhr.es",
    "factorial.es",
)
# paths a tenant's site has; any other path is not a board URL
PATHS = frozenset({"job_posting", "apply"})

OFFICE = re.compile(r"<h3[^>]*>(.*?)</h3>", re.S)
ITEM = re.compile(r"<li class='job-offer-item[^>]*>(.*?)</li>", re.S)
ITEM_URL = re.compile(r"data-job-postings-url='([^']+)'")
ITEM_TITLE = re.compile(r"<div[^>]*font-bold[^>]*>(.*?)</div>", re.S)
HEADING = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)


def _detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        body = clean_html(div_inner(r.text, "class='styledText'"))
        return {"description": body} if body else {}
    except Exception:  # one page failing is not a failed board
        return {}


class Factorial(Vendor):
    name = "factorial"
    label = "Factorial"
    example = "thoth-ai-portugal"
    hint = (
        "It is the subdomain of the careers page: "
        "<slug>.factorialhr.com (or factorial.com, factorialhr.pt)."
    )
    public_url_tpl = "https://{board}.factorialhr.com"
    cdx_queries = tuple((d, "domain") for d in DOMAINS)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if segs and segs[0] not in PATHS:
            return None
        for d in DOMAINS:
            if host.endswith("." + d):
                sub = host[: -len(d) - 1]
                if "." not in sub and valid_slug(sub):
                    return sub.lower()
        return None

    def fetch(self, board, previous=None):
        r = http.get(f"https://{board}.factorialhr.com/")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        html = r.text
        offices = [
            (m.start(), text(m.group(1))) for m in OFFICE.finditer(html)
        ]
        h1 = HEADING.search(html)
        company = text(h1.group(1)) if h1 else ""
        out, seen = [], set()
        for m in ITEM.finditer(html):
            url = ITEM_URL.search(m.group(0))
            title = ITEM_TITLE.search(m.group(1))
            if not url or not title:
                continue
            link = unescape(url.group(1))
            if link in seen:
                continue
            seen.add(link)
            where = next(
                (n for p, n in reversed(offices) if p < m.start()), ""
            )
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=text(title.group(1)),
                    company=company or board,
                    location=where,
                    url=link,
                )
            )
        return enrich(out, previous, _detail)
