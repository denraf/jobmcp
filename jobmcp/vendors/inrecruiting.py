"""InRecruiting (Zucchetti / Intervieweb):
https://inrecruiting.intervieweb.it/<slug>/<lang>/career is the company's
career page, with the open vacancies rendered in it; each vacancy page
(.../<slug>/jobs/<title>-<id>/<lang>/) holds its text."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import parse_qs

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug
from .detail import div_inner, enrich, text

HOST = "inrecruiting.intervieweb.it"
LANGS = ("it", "en", "fr", "de", "es", "pt", "nl", "pl", "ro")
VACANCY = re.compile(
    r"<div class=\"vacancy__title\">.*?<a href=\"([^\"]+/jobs/[^\"]+)\""
    r"[^>]*>\s*<h3>(.*?)</h3>(.*?)(?=vacancy__description|vacancy__render|$)",
    re.S,
)
SUBTITLE = re.compile(
    r"title=\"Location\"[^>]*>.*?</i>\s*<span[^>]*>.*?</span>(.*?)</span>",
    re.S,
)
BODY = re.compile(r"id=\"description__body\"")


def vacancy_detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        body = div_inner(r.text, BODY)
        return {"description": clean_html(body)} if body else {}
    except Exception:  # one page failing is not a failed board
        return {}


class InRecruiting(Vendor):
    name = "inrecruiting"
    label = "InRecruiting"
    example = "colorobbia"
    hint = (
        "It is the first path segment of the career page: "
        "inrecruiting.intervieweb.it/<slug>/it/career."
    )
    public_url_tpl = "https://inrecruiting.intervieweb.it/{board}/en/career"
    cdx_queries = ((HOST + "/*", "prefix"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, query = self.split(url)
        if host != HOST:
            return None
        if segs and segs[0] == "app.php":
            lac = (parse_qs(query).get("LAC") or [""])[0]
            return lac.lower() if valid_slug(lac) and "." not in lac else None
        if len(segs) < 2 or "." in segs[0] or not valid_slug(segs[0]):
            return None
        if segs[1] == "jobs" or (segs[1] in LANGS and segs[2:3] == ["career"]):
            return segs[0].lower()
        return None

    @staticmethod
    def parse_list(html: str) -> list[tuple[str, str, str]]:
        seen, out = set(), []
        for m in VACANCY.finditer(html):
            url = unescape(m.group(1))
            if url in seen:
                continue
            seen.add(url)
            where = SUBTITLE.search(m.group(3))
            out.append(
                (
                    url,
                    text(m.group(2)),
                    text(where.group(1)) if where else "",
                )
            )
        return out

    def fetch(self, board, previous=None):
        r = http.get(f"https://{HOST}/{board}/en/career")
        r.raise_for_status()
        html = r.text
        # an unknown company gets the login page instead of a career page
        if "<title>Inrecruiting | career" not in html:
            raise BoardGone(board)
        jobs = [
            Job(
                vendor=self.name,
                board=board,
                title=title,
                company=board,
                location=where,
                url=url,
            )
            for url, title, where in self.parse_list(html)
        ]
        return enrich(jobs, previous, vacancy_detail)
