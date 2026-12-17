"""onlyfy (Prescreen / XING): https://<slug>.onlyfy.jobs/en lists the open
postings, ten a page (?page=N), in the page's streamed Next.js data; each
posting's page carries its text as JSON-LD."""

from __future__ import annotations

import json
import re

from .. import http
from ..models import Job
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import enrich, page_detail, text

NOT_BOARDS = {"www", "app", "api", "cdn", "login", "support"}
MAX_PAGES = 50
PUSH = re.compile(r"self\.__next_f\.push\(\[1,(\"(?:[^\"\\]|\\.)*\")\]\)")
TITLE = re.compile(r"<title>\s*(.*?)\s*</title>", re.S)


class Onlyfy(SubdomainVendor):
    name = "onlyfy"
    label = "onlyfy"
    example = "dsw21"
    hint = "It is the subdomain: <slug>.onlyfy.jobs."
    public_url_tpl = "https://{board}.onlyfy.jobs/en"
    base_domains = ("onlyfy.jobs",)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    @staticmethod
    def jobs_data(html: str) -> dict | None:
        """The page's `jobsData` ({data, meta}), or None."""
        flight = "".join(json.loads(m.group(1)) for m in PUSH.finditer(html))
        i = flight.find('"jobsData":')
        if i < 0:
            return None
        try:
            data, _ = json.JSONDecoder().raw_decode(flight[i + 11 :])
        except ValueError:
            return None
        return data if isinstance(data.get("data"), list) else None

    def fetch(self, board, previous=None):
        base = f"https://{board}.onlyfy.jobs/en"
        listed, company, page, pages = [], "", 1, 1
        while page <= min(pages, MAX_PAGES):
            r = http.get(base if page == 1 else f"{base}?page={page}")
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            data = self.jobs_data(r.text)
            if data is None:
                raise SoftBlocked(f"{board}: no job list in the page")
            if page == 1:
                t = TITLE.search(r.text)
                company = text(t.group(1)) if t else ""
            pages = int((data.get("meta") or {}).get("totalPages") or 1)
            listed += data["data"]
            page += 1
        seen, out = set(), []
        for j in listed:
            url = j.get("jobAdUrl") or ""
            if not url or url in seen or j.get("areApplicationsStopped"):
                continue
            seen.add(url)
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(j.get("title") or "").strip(),
                    company=company or board,
                    location=(j.get("cityName") or "").strip(),
                    url=url,
                    posted_at=j.get("publishedAt") or "",
                )
            )
        return enrich(out, previous, page_detail)
