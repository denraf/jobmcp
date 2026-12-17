"""HireClick: the job board page https://<slug>.hireclick.com/jobboard/ names
an organisation GUID, and /api/Controllers/JobBoard/GetSettingsAndJobs lists
its postings (a JSON string inside JSON, without the text). Each posting
page carries its text as JSON-LD."""

from __future__ import annotations

import json
import re

from .. import http
from ..models import Job
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import enrich, page_detail

ORG = re.compile(
    r"id=[\"']hdnOrgGuid[\"'][^>]*\bvalue=[\"']([0-9A-Fa-f-]{36})[\"']"
)


class HireClick(SubdomainVendor):
    name = "hireclick"
    label = "HireClick"
    example = "amsautogroup"
    hint = "It is the subdomain: <slug>.hireclick.com/jobboard/."
    public_url_tpl = "https://{board}.hireclick.com/jobboard/"
    base_domains = ("hireclick.com",)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        if board in ("employers", "careers"):
            return None
        return board

    @staticmethod
    def parse_jobs(payload) -> list[Job]:
        """The postings of a GetSettingsAndJobs answer (a JSON document,
        itself JSON-encoded as a string)."""
        data = json.loads(payload) if isinstance(payload, str) else payload
        out = []
        for j in (data or {}).get("JobList") or []:
            out.append(
                Job(
                    vendor="hireclick",
                    board="",
                    title=(j.get("JobTitle") or "").strip(),
                    company="",
                    location=(j.get("JobCity") or "").strip(),
                    url=j.get("JobURL") or "",
                    posted_at="",
                    description="",
                )
            )
        return out

    def fetch(self, board, previous=None):
        base = f"https://{board}.hireclick.com"
        page = http.get(f"{base}/jobboard/")
        if page.status_code in (404, 410) or "404.aspx" in (
            getattr(page, "url", "") or ""
        ):
            raise BoardGone(board)
        page.raise_for_status()
        m = ORG.search(page.text)
        if not m:
            raise SoftBlocked(f"{board}: not a HireClick job board")
        r = http.get(
            f"{base}/api/Controllers/JobBoard/GetSettingsAndJobs",
            params={"orgGUID": m.group(1)},
        )
        r.raise_for_status()
        listed = self.parse_jobs(r.json())
        for j in listed:
            j.board, j.company = board, board
        return enrich(listed, previous, page_detail)
