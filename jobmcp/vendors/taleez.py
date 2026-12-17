"""Taleez: the career site https://<slug>.taleez.com is an app over
/api/careez, which lists the published postings without their text; each
posting's page (https://taleez.com/apply/<slug>) carries it as JSON-LD."""

from __future__ import annotations

from datetime import datetime, timezone

from .. import http
from ..models import Job
from .base import BoardGone, SubdomainVendor, valid_slug
from .detail import enrich, page_detail

NOT_BOARDS = {"www", "app", "api", "files", "support", "help", "blog"}


class Taleez(SubdomainVendor):
    name = "taleez"
    label = "Taleez"
    example = "jobs"
    hint = "It is the subdomain: <slug>.taleez.com."
    public_url_tpl = "https://{board}.taleez.com"
    base_domains = ("taleez.com",)
    uses_previous = True

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        if not host.endswith(".taleez.com"):
            return None
        sub = host[: -len(".taleez.com")]
        if "." in sub or sub in NOT_BOARDS:
            return None
        # "jobs" is Taleez's own board, though it is a reserved word
        return sub if sub == "jobs" or valid_slug(sub) else None

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/").lower()
        if s == "jobs":
            return s
        return super().normalize_board(s)

    @staticmethod
    def _where(job: dict) -> str:
        loc = job.get("location") or {}
        bits = [loc.get("city"), loc.get("region"), loc.get("country")]
        where = ", ".join(dict.fromkeys(b for b in bits if b))
        if job.get("remote"):
            where = f"Remote {where}".strip()
        return where

    @staticmethod
    def _date(ms) -> str:
        try:
            return datetime.fromtimestamp(
                int(ms) / 1000, timezone.utc
            ).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OverflowError, OSError):
            return ""

    def fetch(self, board, previous=None):
        r = http.get(f"https://{board}.taleez.com/api/careez")
        if r.status_code in (401, 404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        try:
            data = r.json()
        except ValueError:
            raise BoardGone(board) from None
        if not isinstance(data, dict) or data.get("activated") is False:
            raise BoardGone(board)
        listed = [
            Job(
                vendor=self.name,
                board=board,
                title=(j.get("label") or "").strip(),
                company=(data.get("name") or board).strip(),
                location=self._where(j),
                url=f"https://taleez.com/apply/{j['slug']}",
                posted_at=self._date(j.get("publishDate")),
            )
            for j in data.get("jobs") or []
            if j.get("slug")
        ]
        return enrich(listed, previous, page_detail)
