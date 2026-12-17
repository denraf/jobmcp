"""Kula: https://careers.kula.ai/<slug> lists the open postings in its page;
each posting page carries its text as JSON-LD."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from .base import SoftBlocked, Vendor, valid_slug
from .detail import enrich, get_page, jobs_of, page_detail, text

HOST = "careers.kula.ai"
ROW = re.compile(
    r"<p[^>]*class=\"chakra-text[^\"]*\"[^>]*>([^<]+)</p>\s*"
    r"<div[^>]*>\s*<p[^>]*class=\"chakra-text[^\"]*\"[^>]*>(.*?)</p>\s*"
    r"</div>\s*</div>\s*<a [^>]*href=\"(/{slug}/\d+-[^\"]*)\"",
    re.S,
)


class Kula(Vendor):
    name = "kula"
    label = "Kula"
    example = "deepscribe"
    hint = "It is the last part of the careers URL: careers.kula.ai/<slug>."
    public_url_tpl = "https://careers.kula.ai/{board}"
    cdx_queries = ((HOST, "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST or not segs or not valid_slug(segs[0]):
            return None
        return segs[0].lower()

    @staticmethod
    def where(meta: str) -> str:
        # "Product Engineering • United States • Full time • Remote"
        parts = [p.strip() for p in text(meta).split("•")]
        loc = parts[1] if len(parts) > 1 else ""
        if parts[-1].lower() == "remote" and len(parts) > 2:
            loc = f"Remote {loc}".strip()
        return loc

    @staticmethod
    def company(html: str, board: str) -> str:
        for m in re.finditer(
            r"<script[^>]*ld\+json[^>]*>(.*?)</script>", html, re.S
        ):
            if '"Organization"' in m.group(1):
                n = re.search(r'"name"\s*:\s*"([^"]*)"', m.group(1))
                if n and n.group(1).strip():
                    return n.group(1).strip()
        return board

    def parse_list(self, html: str, board: str) -> list[tuple]:
        row = re.compile(ROW.pattern.replace("{slug}", re.escape(board)), re.S)
        seen, out = set(), []
        for m in row.finditer(html):
            url = urljoin(f"https://{HOST}/", m.group(3))
            if url not in seen:
                seen.add(url)
                out.append((url, text(m.group(1)), self.where(m.group(2))))
        return out

    def fetch(self, board, previous=None):
        html = get_page(f"https://{HOST}/{board}", board)
        rows = self.parse_list(html, board)
        if not rows and "kula" not in html.lower():
            raise SoftBlocked(f"{board}: not a Kula careers page")
        jobs = jobs_of(self.name, board, rows, self.company(html, board))
        return enrich(jobs, previous, page_detail)
