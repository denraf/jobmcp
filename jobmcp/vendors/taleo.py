"""Taleo Enterprise Edition: a career section lives at
https://<tenant>.taleo.net/careersection/<section>/jobsearch.ftl, so the board
key is "<tenant>/<section>". The page's own JSON search
(/careersection/rest/jobboard/searchjobs, 25 a page) lists the open postings;
the text is only on each posting's page, inside the escaped payload of the
page, which is read for postings not seen before."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import unquote

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor
from .detail import enrich

HOST = re.compile(r"^([a-z0-9][a-z0-9-]*)\.taleo\.net$")
SECTION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,59}$")
PORTAL = re.compile(r"portalNo:\s*'(\d+)'")
MAX_PAGES = 200
NOT_TENANTS = {"www", "tbe", "login", "api", "static", "help"}
SEARCH_BODY = {
    "multilineEnabled": False,
    "sortingSelection": {
        "sortBySelectionParam": "3",
        "ascendingSortingOrder": "false",
    },
    "fieldData": {"fields": {"KEYWORD": "", "LOCATION": ""}, "valid": True},
    "filterSelectionParam": {
        "searchFilterSelections": [
            {"id": i, "selectedValues": []}
            for i in (
                "POSTING_DATE",
                "LOCATION",
                "JOB_FIELD",
                "JOB_TYPE",
                "JOB_SCHEDULE",
                "JOB_LEVEL",
            )
        ]
    },
    "advancedSearchFiltersSelectionParam": {
        "searchFilterSelections": [
            {"id": i, "selectedValues": []}
            for i in (
                "ORGANIZATION",
                "LOCATION",
                "JOB_FIELD",
                "JOB_NUMBER",
                "URGENT_JOB",
                "EMPLOYEE_STATUS",
                "STUDY_LEVEL",
                "WILL_TRAVEL",
                "JOB_SHIFT",
            )
        ]
    },
}


def description_of(html: str) -> str:
    """The posting text of a jobdetail.ftl page: the page carries it
    url-escaped in a '!|!' separated payload, each text field after '!*!'."""
    out = []
    for part in html.split("!|!"):
        if part.startswith("!*!") and len(part) < 60_000:
            body = clean_html(unquote(part[3:]).replace("\\:", ":"))
            if body:
                out.append(body)
    return "\n\n".join(out)


def _date(s: str) -> str:
    try:
        return datetime.strptime(s, "%b %d, %Y").strftime("%Y-%m-%d")
    except ValueError:
        return ""


class Taleo(Vendor):
    name = "taleo"
    label = "Taleo Enterprise"
    example = "hdr/ex"
    hint = (
        "It is <tenant>/<section> from "
        "https://<tenant>.taleo.net/careersection/<section>/jobsearch.ftl."
    )
    public_url_tpl = "https://{board}"
    case_sensitive = True
    cdx_queries = (("taleo.net/careersection/*", "prefix"),)
    uses_previous = True

    def public_url(self, board):
        tenant, section = board.split("/", 1)
        return (
            f"https://{tenant}.taleo.net/careersection/{section}/jobsearch.ftl"
        )

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        m = HOST.match(host)
        if not m or m.group(1) in NOT_TENANTS:
            return None
        if len(segs) < 2 or segs[0].lower() != "careersection":
            return None
        section = segs[1]
        if section.lower() in ("rest", "theme", "images", "static", "css"):
            return None
        if not SECTION.match(section) or "." in section:
            return None
        return f"{m.group(1)}/{section}"

    def normalize_board(self, slug):
        s = (slug or "").strip().strip("/")
        parts = s.split("/")
        if (
            len(parts) != 2
            or not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]*$", parts[0])
            or not SECTION.match(parts[1])
        ):
            raise ValueError(f"{slug!r} is not a Taleo board. {self.hint}")
        return f"{parts[0].lower()}/{parts[1]}"

    @staticmethod
    def detail(url: str) -> dict:
        try:
            r = http.get(url, retries=2)
            if r.status_code != 200:
                return {}
            body = description_of(r.text)
            return {"description": body} if body else {}
        except Exception:  # one page failing is not a failed board
            return {}

    def fetch(self, board, previous=None):
        tenant, section = board.split("/", 1)
        origin = f"https://{tenant}.taleo.net"
        base = f"{origin}/careersection"
        r = http.get(f"{base}/{section}/jobsearch.ftl", params={"lang": "en"})
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        m = PORTAL.search(r.text)
        if not m:
            # a section that does not exist is answered by an error page
            raise BoardGone(board)
        portal = m.group(1)
        listed, seen, total = [], set(), None
        for page in range(1, MAX_PAGES + 1):
            r = http.post(
                f"{base}/rest/jobboard/searchjobs",
                params={"lang": "en", "portal": portal},
                json={**SEARCH_BODY, "pageNo": page},
                headers={
                    "tz": "GMT+00:00",
                    "X-Requested-With": "XMLHttpRequest",
                },
            )
            r.raise_for_status()
            data = r.json()
            if data.get("careerSectionUnAvailable"):
                raise BoardGone(board)
            rows = data.get("requisitionList") or []
            total = (data.get("pagingData") or {}).get("totalCount", total)
            fresh = [x for x in rows if x.get("contestNo") not in seen]
            for x in fresh:
                seen.add(x.get("contestNo"))
                cols = x.get("column") or []
                where = []
                for i in x.get("locationsColumns") or []:
                    cell = cols[i] if i < len(cols) else ""
                    where += re.findall(r'"([^"]+)"', cell) or (
                        [cell] if cell else []
                    )
                date = next((_date(c) for c in cols[1:] if _date(c)), "")
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(cols[0] if cols else "").strip(),
                        company=tenant,
                        location=" / ".join(dict.fromkeys(where)),
                        url=(
                            f"{base}/{section}/jobdetail.ftl"
                            f"?job={x.get('contestNo')}&lang=en"
                        ),
                        posted_at=date,
                    )
                )
            if not fresh or (total is not None and len(listed) >= total):
                break
        if total and not listed:
            raise SoftBlocked(board)
        return enrich(listed, previous, self.detail)
