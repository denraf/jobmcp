"""Odoo (website recruitment app): https://<slug>.odoo.com/jobs lists the
published postings (/jobs/page/N for the rest); each posting's page carries
its text as schema.org microdata."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from .. import http
from ..models import clean_html
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import div_inner, enrich, jobs_of, text

NOT_BOARDS = {
    "www",
    "apps",
    "accounts",
    "demo",
    "download",
    "nightly",
    "runbot",
    "upgrade",
    "test",
}
MAX_PAGES = 30
CARD = re.compile(
    r"<a\b[^>]*href=\"(/jobs/(?:detail/)?[^\"/?#]*-\d+)\"[^>]*>(.*?)</a>",
    re.S,
)
HEAD = re.compile(r"<h[1-6][^>]*>(.*?)</h[1-6]>", re.S)
ADDRESS = re.compile(r"<address\b[^>]*>(.*?)</address>", re.S)
PAGES = re.compile(r"href=\"/jobs/page/(\d+)")


def _meta(html: str, prop: str) -> str:
    m = re.search(rf"itemprop=\"{prop}\"\s+content=\"([^\"]*)\"", html)
    return text(m.group(1)) if m else ""


def body(html: str) -> str:
    """The posting's text: a block marked as the description, else the block
    that follows the header section (a customised page has no marker)."""
    got = div_inner(html, r"itemprop=\"description\"")
    if got:
        return got
    start = html.find("schema.org/JobPosting")
    return div_inner(html[start:], r"</section>\s*<div>") if start >= 0 else ""


def detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        html = r.text
    except Exception:  # one posting page failing is not a failed board
        return {}
    where = ", ".join(
        text(m)
        for p in ("addressLocality", "addressRegion", "addressCountry")
        for m in re.findall(rf"itemprop=\"{p}\"[^>]*>(.*?)</span>", html, re.S)
    )
    out = {
        "title": _meta(html, "title"),
        "company": _meta(html, "name"),
        "posted_at": _meta(html, "datePosted"),
        "location": where,
        "description": clean_html(body(html)),
    }
    return {k: v for k, v in out.items() if v}


class Odoo(SubdomainVendor):
    name = "odoo"
    label = "Odoo"
    example = "gkist-eg"
    hint = "It is the subdomain: <slug>.odoo.com/jobs."
    public_url_tpl = "https://{board}.odoo.com/jobs"
    base_domains = ("odoo.com",)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        if board in NOT_BOARDS:
            return None
        _, segs, _ = self.split(url)
        return board if board and segs[:1] == ["jobs"] else None

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str]]:
        seen, out = set(), []
        for m in CARD.finditer(html):
            url = urljoin(base, m.group(1))
            if url in seen:
                continue
            seen.add(url)
            body = m.group(2)
            head = HEAD.search(body)
            addr = ADDRESS.search(body)
            out.append(
                (
                    url,
                    text(head.group(1)) if head else "",
                    text(addr.group(1)) if addr else "",
                )
            )
        return out

    def fetch(self, board, previous=None):
        base = f"https://{board}.odoo.com/jobs"
        rows, seen, pages, n = [], set(), {1}, 1
        while n in pages and n <= MAX_PAGES:
            r = http.get(base if n == 1 else f"{base}/page/{n}")
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            if n == 1:
                got = urlsplit(getattr(r, "url", "") or base)
                if got.hostname != f"{board}.odoo.com" or (
                    not got.path.startswith("/jobs")
                ):
                    raise BoardGone(board)  # the database is gone
                if "odoo" not in r.text.lower():
                    raise SoftBlocked(f"{board}: not an Odoo website")
            pages.update(int(p) for p in PAGES.findall(r.text))
            fresh = [
                x for x in self.parse_list(r.text, base) if x[0] not in seen
            ]
            seen.update(u for u, _, _ in fresh)
            rows += fresh
            n += 1
        company = board
        return enrich(
            jobs_of(self.name, board, rows, company), previous, detail
        )
