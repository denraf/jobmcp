"""SchoolSpring (K-12 districts): https://<slug>.schoolspring.com. The site is
a single-page app on top of a public JSON API: asking it for a district's
subdomain lists that district's open postings, 100 to a page, and each
posting's own endpoint carries its text. A subdomain that does not exist
answers like a district with no postings."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import SubdomainVendor
from .detail import enrich

API = "https://api.schoolspring.com/api/Jobs"
PAGE = 100
MAX_PAGES = 100
NOT_BOARDS = {"www", "api", "admin", "app", "login", "mobile"}
SEARCH = {
    "keyword": "",
    "location": "",
    "category": "",
    "gradelevel": "",
    "jobtype": "",
    "organization": "",
    "swLat": "",
    "swLon": "",
    "neLat": "",
    "neLon": "",
    "sortDateAscending": "false",
}


def _detail(url: str) -> dict:
    """The text of one posting. {} when it cannot be read."""
    job_id = url.rsplit("jobid=", 1)[-1]
    if not job_id.isdigit():
        return {}
    try:
        r = http.get(f"{API}/{job_id}", retries=2)
        if r.status_code != 200:
            return {}
        info = ((r.json() or {}).get("value") or {}).get("jobInfo") or {}
    except Exception:  # one posting failing is not a failed board
        return {}
    out = {
        "description": clean_html(info.get("jobDescription")),
        "posted_at": info.get("displayDate") or info.get("postDate") or "",
        "company": (info.get("employerName") or "").strip(),
    }
    return {k: v for k, v in out.items() if v}


class SchoolSpring(SubdomainVendor):
    name = "schoolspring"
    label = "SchoolSpring"
    example = "scottsdale"
    hint = "It is the subdomain: <slug>.schoolspring.com."
    public_url_tpl = "https://{board}.schoolspring.com"
    base_domains = ("schoolspring.com",)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    def fetch(self, board, previous=None):
        listed: list[Job] = []
        seen: set[int] = set()
        for page in range(1, MAX_PAGES + 1):
            r = http.get(
                f"{API}/GetPagedJobsWithSearch",
                params={
                    "domainName": f"{board}.schoolspring.com",
                    "page": page,
                    "size": PAGE,
                    **SEARCH,
                },
            )
            r.raise_for_status()
            rows = ((r.json() or {}).get("value") or {}).get("jobsList") or []
            for j in rows:
                jid = j.get("jobId")
                if not jid or jid in seen:
                    continue
                seen.add(jid)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(j.get("title") or "").strip(),
                        company=(j.get("employer") or "").strip() or board,
                        location=(j.get("location") or "").strip(),
                        url=f"https://{board}.schoolspring.com/?jobid={jid}",
                        posted_at=j.get("displayDate") or "",
                    )
                )
            if len(rows) < PAGE:
                break
        return enrich(listed, previous, _detail)
