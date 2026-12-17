"""Deel: https://jobs.deel.com/<slug> is a Next.js page whose flight payload
(`self.__next_f.push`) carries every open posting; the text of each one sits
in a separate "T" row of the same payload."""

from __future__ import annotations

import json
import re

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor, valid_slug

PUSH = re.compile(
    r"self\.__next_f\.push\(\[1,(\"(?:[^\"\\]|\\.)*\")\]\)", re.S
)
TEXT_ROW = re.compile(rb"(?:^|\n)([0-9a-f]+):T([0-9a-f]+),")


class Deel(Vendor):
    name = "deel"
    label = "Deel"
    example = "dfns"
    hint = "It is the last part of the careers URL: jobs.deel.com/<slug>."
    public_url_tpl = "https://jobs.deel.com/{board}"
    cdx_queries = (("jobs.deel.com", "domain"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != "jobs.deel.com" or not segs or not valid_slug(segs[0]):
            return None
        return segs[0].lower()

    @staticmethod
    def flight(html: str) -> bytes:
        """The concatenated flight payload of the page."""
        parts = []
        for m in PUSH.finditer(html):
            try:
                parts.append(json.loads(m.group(1)))
            except ValueError:
                continue
        return "".join(parts).encode()

    @staticmethod
    def text_rows(flight: bytes) -> dict[str, str]:
        """id -> text of the "id:T<hex length>,<text>" rows (the length counts
        bytes)."""
        rows, pos = {}, 0
        while m := TEXT_ROW.search(flight, pos):
            size = int(m.group(2), 16)
            body = flight[m.end() : m.end() + size]
            rows[m.group(1).decode()] = body.decode("utf-8", "replace")
            pos = m.end() + size
        return rows

    @staticmethod
    def postings(flight: bytes) -> list | None:
        text = flight.decode("utf-8", "replace")
        i = text.find('"jobPostings":')
        if i < 0:
            return None
        try:
            arr, _ = json.JSONDecoder().raw_decode(
                text[i + len('"jobPostings":') :]
            )
        except ValueError:
            return None
        return arr if isinstance(arr, list) else None

    @staticmethod
    def _location(job: dict) -> str:
        names = []
        for jl in job.get("jobLocations") or []:
            loc = (jl or {}).get("location") or {}
            country = (loc.get("country") or {}).get("name")
            names.append(", ".join(x for x in (loc.get("name"), country) if x))
        where = " / ".join(dict.fromkeys(n for n in names if n))
        if job.get("workArrangementEnum") == "REMOTE":
            where = f"Remote {where}".strip()
        return where

    def fetch(self, board):
        r = http.get(f"https://jobs.deel.com/{board}")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        flight = self.flight(r.text)
        if b"careerPageSettings" not in flight:
            raise BoardGone(board)  # "Job Board Not Found"
        rows = self.text_rows(flight)
        listed = self.postings(flight)
        if listed is None:
            raise SoftBlocked(f"{board}: no postings in the page")
        name = re.search(rb'"preferredOrganizationName":"([^"]*)"', flight)
        company = name.group(1).decode("utf-8", "replace") if name else board
        out = []
        for p in listed:
            desc = p.get("richtextDescription") or ""
            if desc.startswith("$"):
                desc = rows.get(desc[1:], "")
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(p.get("title") or "").strip(),
                    company=company or board,
                    location=self._location(p.get("job") or {}),
                    url=f"https://jobs.deel.com/{board}/job-details/{p['id']}",
                    posted_at=str(p.get("createdAt") or ""),
                    description=clean_html(desc),
                )
            )
        return out
