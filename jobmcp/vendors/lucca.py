"""Lucca (Poplee recruitment): https://jobs.world.luccasoftware.com/<slug>
lists the open postings in its page; each posting's page has its text."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from .. import http
from ..models import clean_html
from .base import SoftBlocked, Vendor, valid_slug
from .detail import div_inner, enrich, get_page, jobs_of, text

HOST = "jobs.world.luccasoftware.com"
ITEM = re.compile(r"<li class=\"jobBoard-offers-item\b")
LINK = re.compile(
    r"class=\"jobBoard-offers-item-link[^\"]*\"\s*href=\"([^\"]+)\"[^>]*>"
    r"(.*?)</a>",
    re.S,
)
TAG = re.compile(r"<span class=\"tag[^\"]*\"[^>]*>(.*?)</span>", re.S)
LOGO = re.compile(
    r"class=\"jobBoard-header-logo\"[^>]*?\balt=\"([^\"]*)\"", re.S
)


def _one(pat: str, html: str) -> str:
    m = re.search(pat, html, re.S)
    return text(m.group(1)) if m else ""


def detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        html = r.text
    except Exception:  # one posting page failing is not a failed board
        return {}
    out = {
        "title": _one(
            r"data-testid=\"job-offer-title\"[^>]*>(.*?)</h1>", html
        ),
        "company": _one(
            r"class=\"jobOffer-article-company[^\"]*\"[^>]*>(.*?)</div>", html
        ),
        "location": _one(
            r"data-testid=\"job-offer-location\"[^>]*>(.*?)</span>", html
        ),
        "description": clean_html(
            div_inner(html, r"class=\"jobOffer-article-content")
        ),
    }
    return {k: v for k, v in out.items() if v}


class Lucca(Vendor):
    name = "lucca"
    label = "Lucca"
    example = "lucca"
    hint = (
        "It is the last part of the careers URL: "
        "jobs.world.luccasoftware.com/<slug>."
    )
    public_url_tpl = "https://jobs.world.luccasoftware.com/{board}"
    cdx_queries = ((HOST, "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST or not segs or not valid_slug(segs[0]):
            return None
        return segs[0].lower()

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str]]:
        seen, out = set(), []
        for chunk in ITEM.split(html)[1:]:
            chunk = chunk.split("</li>", 1)[0]
            m = LINK.search(chunk)
            if not m:
                continue
            url = urljoin(base, m.group(1))
            if url in seen:
                continue
            seen.add(url)
            tag = TAG.search(chunk)
            out.append(
                (url, text(m.group(2)), text(tag.group(1)) if tag else "")
            )
        return out

    def fetch(self, board, previous=None):
        base = f"https://{HOST}/{board}"
        html = get_page(base, board)
        rows = self.parse_list(html, base)
        if not rows and "jobBoard" not in html:
            raise SoftBlocked(f"{board}: not a Lucca job board")
        logo = LOGO.search(html)
        company = text(logo.group(1)) if logo else ""
        jobs = jobs_of(self.name, board, rows, company)
        return enrich(jobs, previous, detail)
