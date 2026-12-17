"""Talentech career sites: https://jobs.talentech.com/<slug>. The page names
its feed (careersites-api.talentech.io/feed/<id>?domain_id=<id>), a JSON list
of the open postings without their text; each posting's page carries the text
(its layout differs per site, so the whole <main> is read)."""

from __future__ import annotations

import re

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug
from .detail import enrich

FEED = re.compile(
    r"https://careersites-api\.talentech\.io/feed/[0-9a-f-]{36}"
    r"\?domain_id=[0-9a-f-]{36}"
)
MAIN = re.compile(r"<main\b[^>]*>(.*?)</main>", re.S | re.I)
SKIP = re.compile(r"<(script|style|nav|header|footer)\b.*?</\1>", re.S | re.I)
NOT_BOARDS = {"static", "api", "public", "login", "assets"}


class Talentech(Vendor):
    name = "talentech"
    label = "Talentech"
    example = "discreadis"
    hint = "It is the first path segment of https://jobs.talentech.com/<slug>."
    public_url_tpl = "https://jobs.talentech.com/{board}"
    cdx_queries = (("jobs.talentech.com", "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != "jobs.talentech.com" or not segs:
            return None
        s = segs[0]
        if s.lower() in NOT_BOARDS or not valid_slug(s):
            return None
        return s.lower()

    @staticmethod
    def detail(url: str) -> dict:
        try:
            r = http.get(url, retries=2)
            if r.status_code != 200:
                return {}
            m = MAIN.search(r.text)
            body = clean_html(SKIP.sub("", m.group(1))) if m else ""
            return {"description": body} if body else {}
        except Exception:  # one page failing is not a failed board
            return {}

    def fetch(self, board, previous=None):
        r = http.get(f"https://jobs.talentech.com/{board}")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        feed = FEED.search(r.text)
        if not feed:
            raise BoardGone(board)  # not a career site (or no job list)
        f = http.get(feed.group(0).replace("&amp;", "&"))
        f.raise_for_status()
        data = f.json()
        listed = []
        for j in data if isinstance(data, list) else []:
            url = j.get("job_ad") or ""
            if not url.startswith("http"):
                continue
            where = (j.get("location") or "").strip()
            if str(j.get("workplace_type") or "").lower() == "remote":
                where = f"Remote {where}".strip()
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(j.get("title") or "").strip(),
                    company=board,
                    location=where,
                    url=url,
                )
            )
        return enrich(listed, previous, self.detail)
