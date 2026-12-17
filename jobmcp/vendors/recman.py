"""Recman (Nordic recruitment): https://<slug>.recman.page. The site is a
single-page app, but /sitemap.xml names every open posting and each posting
page carries its text as JSON-LD. A tenant that is gone is redirected to
/unknown."""

from __future__ import annotations

import re

from .. import http
from ..models import Job
from .base import BoardGone, SubdomainVendor
from .detail import enrich, page_detail

JOB_URL = re.compile(r"<loc>\s*(https://[^<\s]+/job/\d+)\s*</loc>", re.I)
NOT_BOARDS = {"www", "api", "app", "hub", "cp", "cdn", "login", "admin"}


class Recman(SubdomainVendor):
    name = "recman"
    label = "Recman"
    example = "greatpeople"
    hint = "It is the subdomain: <slug>.recman.page."
    public_url_tpl = "https://{board}.recman.page/jobs"
    base_domains = ("recman.page",)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    def fetch(self, board, previous=None):
        r = http.get(f"https://{board}.recman.page/sitemap.xml")
        if r.status_code in (404, 410) or (
            getattr(r, "url", "") or ""
        ).endswith("/unknown"):
            raise BoardGone(board)
        r.raise_for_status()
        listed, seen = [], set()
        previous = previous or {}
        for url in JOB_URL.findall(r.text):
            if url in seen:
                continue
            seen.add(url)
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=previous[url].title if url in previous else "",
                    company=board,
                    location="",
                    url=url,
                )
            )
        jobs = enrich(listed, previous, page_detail)
        # a posting whose page could not be read has no title yet: it is
        # listed again on the next sync, once its page answers
        return [j for j in jobs if j.title]
