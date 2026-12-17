"""HiringRoom: https://<slug>.hiringroom.com/jobs lists the open vacancies
(server-rendered cards); each vacancy page holds its text."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urljoin

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, SubdomainVendor
from .detail import div_inner, enrich, get_page, text

CARD = re.compile(
    r"<a[^>]*href=[\"'](/jobs/get_vacancy/[0-9a-f]{24})[\"'][^>]*>(.*?)</a>",
    re.S | re.I,
)
TITLE = re.compile(r"<h4[^>]*name__vacancy[^>]*>(.*?)</h4>", re.S | re.I)
WHERE = re.compile(r"hr-Location-pin[^>]*></i>(.*?)</span>", re.S | re.I)
BODY = re.compile(r"job-description-content")


def vacancy_detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        body = div_inner(r.text, BODY)
        return {"description": clean_html(body)} if body else {}
    except Exception:  # one page failing is not a failed board
        return {}


class HiringRoom(SubdomainVendor):
    name = "hiringroom"
    label = "HiringRoom"
    example = "tbo"
    hint = "It is the subdomain: <slug>.hiringroom.com."
    public_url_tpl = "https://{board}.hiringroom.com/jobs"
    base_domains = ("hiringroom.com",)
    uses_previous = True

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str]]:
        seen, out = set(), []
        for href, body in CARD.findall(html):
            title = TITLE.search(body)
            if not title:
                continue
            url = urljoin(base, href)
            if url in seen:
                continue
            seen.add(url)
            where = WHERE.search(body)
            out.append(
                (
                    url,
                    text(title.group(1)),
                    text(unescape(where.group(1))) if where else "",
                )
            )
        return out

    def fetch(self, board, previous=None):
        base = f"https://{board}.hiringroom.com/jobs"
        html = get_page(base, board)
        rows = self.parse_list(html, base)
        if not rows and "amountVacancies" not in html:
            raise SoftBlocked(f"{board}: not a HiringRoom careers page")
        jobs = [
            Job(
                vendor=self.name,
                board=board,
                title=title,
                company=board,
                location=where,
                url=url,
            )
            for url, title, where in rows
        ]
        return enrich(jobs, previous, vacancy_detail)
