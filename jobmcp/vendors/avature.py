"""Avature: https://<tenant>.avature.net/<site path>/SearchJobs lists the open
postings a handful to the page (6 to 12, `jobOffset` pages it, and the page
names its own "next" link); /JobDetail/<slug>/<id> holds the text. The site
path differs per tenant (/careers, /en_US/main, ...) so the board key is
"<tenant>/<site path>": bloomberg/careers, careers/en_US/main."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urljoin, urlsplit

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor
from .detail import div_inner, enrich, text

DOMAIN = "avature.net"
MARKERS = {"searchjobs", "jobdetail", "savedjobs", "applicationmethods"}
MAX_PAGES = 200
ARTICLE = re.compile(r"<article\b", re.I)
TITLE = re.compile(
    r'<h3\b[^>]*>\s*<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I
)
LOCATION = re.compile(
    r'class="[^"]*list-item-location[^"]*"[^>]*>(.*?)</', re.S | re.I
)
NEXT = re.compile(r"<a\b[^>]*paginationNextLink[^>]*>", re.I)
HREF = re.compile(r'href="([^"]+)"', re.I)
FIELD = re.compile(
    r'<div[^>]*class="[^"]*article__content__view__field__value'
)
PART = re.compile(r"^[A-Za-z0-9_.-]+$")


def _tenant(s: str) -> bool:
    """A tenant host label ('careers' is Avature's own, so not reserved)."""
    return bool(PART.match(s)) and s.lower() not in {"www", "docs", "api"}


class Avature(Vendor):
    name = "avature"
    label = "Avature"
    example = "bloomberg/careers"
    hint = (
        "<tenant>/<site path> of the careers URL: for "
        "bloomberg.avature.net/careers/SearchJobs it is bloomberg/careers."
    )
    public_url_tpl = "https://{tenant}.avature.net/{path}/SearchJobs"
    cdx_queries = ((DOMAIN, "domain"),)
    case_sensitive = True  # the site path is (en_US)
    uses_previous = True

    def public_url(self, board):
        tenant, _, path = board.partition("/")
        return f"https://{tenant}.{DOMAIN}/{path}/SearchJobs"

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if not host.endswith("." + DOMAIN):
            return None
        tenant = host[: -len(DOMAIN) - 1]
        if "." in tenant or not _tenant(tenant):
            return None
        for i, seg in enumerate(segs):
            if seg.lower() in MARKERS:
                path = segs[:i]
                break
        else:
            return None
        if not path or not all(PART.match(s) for s in path):
            return None
        return "/".join([tenant.lower(), *path])

    def normalize_board(self, slug):
        parts = [p for p in (slug or "").strip().strip("/").split("/") if p]
        if len(parts) < 2 or not _tenant(parts[0]):
            msg = f"{slug!r} is not a valid avature board. {self.hint}"
            raise ValueError(msg)
        if not all(PART.match(p) for p in parts[1:]):
            raise ValueError(f"{slug!r} is not a valid avature board.")
        return "/".join([parts[0].lower(), *parts[1:]])

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str]]:
        """[(url, title, location)] of one list page."""
        out = []
        for chunk in ARTICLE.split(html or "")[1:]:
            m = TITLE.search(chunk)
            if not m or "/JobDetail" not in m.group(1):
                continue
            where = LOCATION.search(chunk)
            out.append(
                (
                    urljoin(base, unescape(m.group(1))),
                    text(m.group(2)),
                    text(where.group(1)) if where else "",
                )
            )
        return out

    @staticmethod
    def next_page(html: str, base: str) -> str:
        tag = NEXT.search(html or "")
        href = HREF.search(tag.group(0)) if tag else None
        return urljoin(base, unescape(href.group(1))) if href else ""

    def fetch(self, board, previous=None):
        tenant, _, path = board.partition("/")
        url = f"https://{tenant}.{DOMAIN}/{path}/SearchJobs"
        listed, seen_pages, seen = [], set(), set()
        while url and url not in seen_pages:
            if len(seen_pages) >= MAX_PAGES:
                raise SoftBlocked(f"{board}: no end to the listing")
            seen_pages.add(url)
            r = http.get(url)
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            for u, title, where in self.parse_list(r.text, url):
                if u in seen:
                    continue
                seen.add(u)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=title,
                        company=tenant,
                        location=where,
                        url=u,
                    )
                )
            url = self.next_page(r.text, url)
            if url and urlsplit(url).hostname != f"{tenant}.{DOMAIN}":
                break
        return enrich(listed, previous, self.detail)

    @staticmethod
    def detail(url: str) -> dict:
        """The text of a posting page: its long field values (the short ones
        are the place, the category, the id)."""
        try:
            r = http.get(url, retries=2)
            if r.status_code != 200:
                return {}
            html, parts = r.text, []
            for m in FIELD.finditer(html):
                block = div_inner(html[m.start() :], FIELD)
                if len(text(block)) >= 40:
                    parts.append(clean_html(block))
            body = "\n\n".join(dict.fromkeys(p for p in parts if p))
            return {"description": body} if body else {}
        except Exception:  # one posting page failing is not a failed board
            return {}
