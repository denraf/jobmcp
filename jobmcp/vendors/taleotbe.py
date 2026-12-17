"""Taleo Business Edition: the career center of an organisation lives at
https://<host>.tbe.taleo.net/<instance>/ats/careers/v2/searchResults?org=<org>
&cws=<n>, so the board key is "<instance>/<org>/<n>" (host and instance are
the same name, the instance having a number after it). The list is paged by a
cookie-bound "next" link, 10 a page; each posting's page has JSON-LD."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import parse_qs

from .. import http
from ..models import Job
from .base import BoardGone, Vendor
from .detail import enrich, page_detail, text

INSTANCE = re.compile(r"^([a-z]+)(\d+)$")
LINK = re.compile(
    r'<a[^>]*\bhref="([^"]*viewRequisition\?[^"]*)"[^>]*\bviewJobLink\b'
    r"[^>]*>(.*?)</a>",
    re.S | re.I,
)
INFO = re.compile(
    r"oracletaleocwsv2-head-title.*?</h4>(.*?)</div>\s*<!--/\.accordion-head-info",
    re.S | re.I,
)
CELL = re.compile(r"<div[^>]*>(.*?)</div>", re.S | re.I)
MAX_PAGES = 100
PAGE = 10


class TaleoBE(Vendor):
    name = "taleotbe"
    label = "Taleo Business Edition"
    example = "phe02/CAMBRIDGEMA/37"
    hint = (
        "It is <instance>/<org>/<cws> from the career center URL "
        "https://<host>.tbe.taleo.net/<instance>/ats/careers/v2/"
        "searchResults?org=<org>&cws=<cws>."
    )
    case_sensitive = True
    cdx_queries = (("tbe.taleo.net", "domain"),)
    uses_previous = True

    def public_url(self, board):
        inst, org, cws = board.split("/")
        host = INSTANCE.match(inst).group(1)
        return (
            f"https://{host}.tbe.taleo.net/{inst}/ats/careers/v2/"
            f"searchResults?org={org}&cws={cws}"
        )

    def board_from_url(self, url):
        host, segs, query = self.split(url)
        if not host.endswith(".tbe.taleo.net") or len(segs) < 3:
            return None
        inst = segs[0].lower()
        m = INSTANCE.match(inst)
        if not m or host != f"{m.group(1)}.tbe.taleo.net":
            return None
        if segs[1:3] != ["ats", "careers"]:
            return None
        q = {k.lower(): v[0] for k, v in parse_qs(query).items()}
        org, cws = q.get("org", ""), q.get("cws", "")
        if not re.match(r"^[A-Za-z0-9_-]+$", org) or not cws.isdigit():
            return None
        return f"{inst}/{org}/{cws}"

    def normalize_board(self, slug):
        parts = (slug or "").strip().strip("/").split("/")
        if (
            len(parts) != 3
            or not INSTANCE.match(parts[0].lower())
            or not re.match(r"^[A-Za-z0-9_-]+$", parts[1])
            or not parts[2].isdigit()
        ):
            raise ValueError(f"{slug!r} is not a Taleo BE board. {self.hint}")
        return f"{parts[0].lower()}/{parts[1]}/{parts[2]}"

    @staticmethod
    def parse_list(html: str) -> list[tuple[str, str, str]]:
        """[(url, title, location)] of one page. The three cells under the
        title are the close date, the category and the location."""
        out = []
        for chunk in html.split("oracletaleocwsv2-accordion-block")[1:]:
            m = LINK.search(chunk)
            if not m:
                continue
            info = INFO.search(chunk)
            cells = (
                [text(c) for c in CELL.findall(info.group(1))] if info else []
            )
            where = cells[2] if len(cells) > 2 else ""
            out.append(
                (
                    unescape(m.group(1)),
                    text(m.group(2)),
                    "" if where.lower() == "none" else where,
                )
            )
        return out

    def fetch(self, board, previous=None):
        inst, org, cws = board.split("/")
        host = INSTANCE.match(inst).group(1)
        base = f"https://{host}.tbe.taleo.net/{inst}/ats/careers/v2"
        s = http.make_session(1)  # the "next" link is bound to a cookie
        r = http.get(
            f"{base}/searchResults",
            params={"org": org, "cws": cws},
            session=s,
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        if "oracletaleocwsv2" not in r.text:
            raise BoardGone(board)  # an unknown org gets the login page
        rows, seen = [], set()
        for page in range(MAX_PAGES):
            fresh = [x for x in self.parse_list(r.text) if x[0] not in seen]
            seen.update(x[0] for x in fresh)
            rows += fresh
            if len(fresh) < PAGE:
                break
            r = http.get(
                f"{base}/searchResults",
                params={"next": "", "rowFrom": (page + 1) * PAGE},
                session=s,
            )
            r.raise_for_status()
        listed = [
            Job(
                vendor=self.name,
                board=board,
                title=title,
                company=org,
                location=where,
                url=url,
            )
            for url, title, where in rows
        ]
        return enrich(listed, previous, page_detail)
