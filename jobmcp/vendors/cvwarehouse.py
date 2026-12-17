"""CVWarehouse: https://jobpage.cvwarehouse.com/?companyGuid=<guid> is the
company's job site. Its pages carry the full text of the postings they list
(hidden blocks, one per posting); a company with sections lists its postings
on one page per section, linked from the front page."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor
from .detail import div_inner, text

HOST = "jobpage.cvwarehouse.com"
GUID = re.compile(r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
BLOCK = re.compile(r'<div[^>]*data-jobdetail-job-id="(\d+)"', re.I)
SECTION = re.compile(r"[?&;]section=([0-9a-f-]{36})", re.I)
TITLE = re.compile(r"<title>([^<]*)", re.I)
H2 = re.compile(r'<h2[^>]*class="job-title"[^>]*>(.*?)</h2>', re.S | re.I)
LOC = re.compile(r'<div class="location">(.*?)</div>', re.S | re.I)
DESC = re.compile(r'<div[^>]*class="[^"]*jobDescriptionText[^"]*"')
MAX_SECTIONS = 40


class CVWarehouse(Vendor):
    name = "cvwarehouse"
    label = "CVWarehouse"
    example = "a24ffcf5-b5fa-4bd8-87e6-f2f6b7d967c8"
    hint = (
        "It is the companyGuid in the careers URL: "
        "jobpage.cvwarehouse.com/?companyGuid=<guid>."
    )
    public_url_tpl = "https://jobpage.cvwarehouse.com/?companyGuid={board}"
    cdx_queries = (("jobpage.cvwarehouse.com", "domain"),)

    def board_from_url(self, url):
        from urllib.parse import parse_qs, urlsplit

        u = urlsplit(url)
        if (u.hostname or "").lower() != HOST:
            return None
        q = {k.lower(): v for k, v in parse_qs(u.query).items()}
        guid = (q.get("companyguid") or [""])[0].lower()
        return guid if GUID.match(guid) else None

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/").lower()
        if not GUID.match(s):
            raise ValueError(
                f"{slug!r} is not a CVWarehouse companyGuid. {self.hint}"
            )
        return s

    @staticmethod
    def parse(html: str, board: str) -> dict[str, Job]:
        marks = list(BLOCK.finditer(html))
        out: dict[str, Job] = {}
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(html)
            seg = html[m.start() : end]
            t = H2.search(seg)
            title = text(t.group(1)) if t else ""
            if not title:
                continue
            loc = LOC.search(seg)
            out[m.group(1)] = Job(
                vendor="cvwarehouse",
                board=board,
                title=title,
                company=board,
                location=text(loc.group(1)) if loc else "",
                url=(f"https://{HOST}/?companyGuid={board}&job={m.group(1)}"),
                description=clean_html(div_inner(seg, DESC)),
            )
        return out

    def _page(self, board: str, section: str = "") -> str:
        url = f"https://{HOST}/?companyGuid={board}&lang=en-US"
        if section:
            url += f"&section={section}"
        r = http.get(url)
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        return r.text

    def fetch(self, board):
        html = self._page(board)
        title = TITLE.search(html)
        if title and unescape(title.group(1)).strip().lower() in (
            "job not available",
            "job niet beschikbaar",
        ):
            raise BoardGone(board)
        jobs = self.parse(html, board)
        sections = list(dict.fromkeys(SECTION.findall(html.lower())))
        for s in sections[:MAX_SECTIONS]:
            for k, j in self.parse(self._page(board, s), board).items():
                jobs.setdefault(k, j)
        return list(jobs.values())
