"""Jobylon: https://cdn.jobylon.com/jobs/companies/<id>/embed/v2/ is the
company's job widget; its page carries every open posting as a JavaScript
object literal. Each posting's own page (emp.jobylon.com/jobs/...) has its
text as JSON-LD."""

from __future__ import annotations

import re

from .. import http
from ..models import Job
from .base import BoardGone, SoftBlocked, Vendor
from .detail import enrich, page_detail

MARK = "JBL.embed_v2['jobs']"
SPLIT = re.compile(r"\n\s*\{\s*\n\s*id: '(?=\d+')")
JS_ESC = re.compile(r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})|\\(.)", re.S)
SIMPLE = {"n": "\n", "t": "\t", "r": "\r"}
NUM = re.compile(r"^\d{1,12}$")


def unjs(s: str) -> str:
    """The value of a JavaScript single-quoted string literal's body."""

    def one(m):
        if m.group(1) or m.group(2):
            return chr(int(m.group(1) or m.group(2), 16))
        return SIMPLE.get(m.group(3), m.group(3))

    return JS_ESC.sub(one, s)


def field(block: str, name: str) -> str:
    m = re.search(rf"\b{name}:\s*'((?:[^'\\\n]|\\.)*)'", block)
    return unjs(m.group(1)).strip() if m else ""


class Jobylon(Vendor):
    name = "jobylon"
    label = "Jobylon"
    example = "1234"
    hint = (
        "It is the number in the widget URL: "
        "cdn.jobylon.com/jobs/companies/<id>/embed/v2/ "
        "(or emp.jobylon.com/companies/<id>-<name>)."
    )
    public_url_tpl = "https://emp.jobylon.com/companies/{board}/"
    cdx_queries = (
        ("cdn.jobylon.com", "domain"),
        ("emp.jobylon.com", "domain"),
    )
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host == "cdn.jobylon.com":
            ok = len(segs) >= 3 and segs[:2] == ["jobs", "companies"]
            cid = segs[2] if ok else ""
        elif host == "emp.jobylon.com":
            ok = len(segs) >= 2 and segs[0] == "companies"
            cid = segs[1].split("-")[0] if ok else ""
        else:
            return None
        return cid if NUM.match(cid) else None

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/")
        if not NUM.match(s):
            msg = f"{slug!r} is not a Jobylon company id. {self.hint}"
            raise ValueError(msg)
        return s

    @staticmethod
    def parse(html: str, board: str) -> list[Job] | None:
        """The postings of a widget page, or None if it has no job list."""
        if MARK not in html:
            return None
        body = html.split(MARK, 1)[1]
        out = []
        for block in SPLIT.split(body)[1:]:
            url = field(block, "url")
            if not url or re.search(r"is_internal:\s*true", block):
                continue
            if url.startswith("/"):
                url = "https://emp.jobylon.com" + url
            out.append(
                Job(
                    vendor="jobylon",
                    board=board,
                    title=field(block, "title"),
                    company=field(block, "company") or board,
                    location=field(block, "locations_text"),
                    url=url,
                )
            )
        return out

    def fetch(self, board, previous=None):
        r = http.get(
            f"https://cdn.jobylon.com/jobs/companies/{board}/embed/v2/"
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        jobs = self.parse(r.text, board)
        if jobs is None:
            raise SoftBlocked(f"{board}: not a Jobylon job widget")
        return enrich(jobs, previous, page_detail)
