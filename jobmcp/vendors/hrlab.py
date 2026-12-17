"""HRlab: https://app.hrlab.de/<lang>/jobs/<tenant> lists the open postings
(two page templates in use); each posting page has the text, as JSON-LD or,
on the older template, in the announcement block."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug
from .detail import div_inner, enrich, json_ld_posting, ld_fields, text

HOST = "app.hrlab.de"
LANG = re.compile(r"^[a-z]{2}$")
H3 = re.compile(r"<h3[^>]*>(.*?)</h3>", re.S | re.I)
SPAN = re.compile(r"<span[^>]*>(.*?)</span>", re.S | re.I)
BLOCK = re.compile(r"announcement__details--block")


class HRlab(Vendor):
    name = "hrlab"
    label = "HRlab"
    example = "kern"
    hint = (
        "It is the last part of the careers URL: app.hrlab.de/en/jobs/<slug>."
    )
    public_url_tpl = "https://app.hrlab.de/en/jobs/{board}"
    cdx_queries = (("app.hrlab.de", "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST or len(segs) < 3 or not LANG.match(segs[0]):
            return None
        if segs[1] != "jobs" or not valid_slug(segs[2]):
            return None
        return segs[2].lower()

    @staticmethod
    def parse(html: str, board: str) -> list[Job]:
        link = re.compile(
            r'<a\b[^>]*href="(/[a-z]{2}/jobs/'
            + re.escape(board)
            + r'/(\d+))(?:[?/][^"]*)?"[^>]*>(.*?)</a>'
            + r"(\s*<span[^>]*>.*?</span>)?",
            re.S | re.I,
        )
        out: dict[str, Job] = {}
        for m in link.finditer(html):
            path, jid, inner, after = m.groups()
            if jid in out:
                continue
            h3 = H3.search(inner)
            title = text(h3.group(1) if h3 else inner)
            if not title:
                continue
            sp = SPAN.search(inner) or SPAN.search(after or "")
            where = text(sp.group(1)) if sp else ""
            out[jid] = Job(
                vendor="hrlab",
                board=board,
                title=title,
                company=board,
                # "Full time - Aachen": the place is the last part
                location=where.rsplit(" - ", 1)[-1] if where else "",
                url=f"https://{HOST}{path}",
            )
        return list(out.values())

    @staticmethod
    def detail(url: str) -> dict:
        try:
            r = http.get(url, retries=2)
            if r.status_code != 200:
                return {}
            it = json_ld_posting(r.text)
            if it:
                d = ld_fields(it)
                d.pop("title", None)  # the list has the full title
                return d
            body = clean_html(div_inner(r.text, BLOCK))
            return {"description": body} if body else {}
        except Exception:  # one posting page failing is not a failed board
            return {}

    def fetch(self, board, previous=None):
        r = http.get(f"https://{HOST}/en/jobs/{board}")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        listed = self.parse(unescape(r.text), board)
        m = re.search(r"<title>([^<|]*)\|\s*([^<]*)</title>", r.text)
        company = text(m.group(2)) if m else ""
        for j in listed:
            j.company = company or board
        return enrich(listed, previous, self.detail)
