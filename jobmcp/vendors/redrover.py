"""Red Rover K12 (school-district hiring): https://jobs.redroverk12.com/org/
<id or path>. The page is a Next.js app over a public GraphQL API
(api.redroverk12.com/graphql, the "unauthenticated" job-seeker queries): one
search lists the open postings of an organisation, and a posting's own query
carries its text."""

from __future__ import annotations

from datetime import datetime, timezone

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug
from .detail import enrich

GRAPHQL = "https://api.redroverk12.com/graphql"
HOST = "jobs.redroverk12.com"

SEARCH = """query GetJobPostings($search: JobPostingSearchInput!) {
  jobSeekerSiteUnauthenticated {
    jobPostingSearch(search: $search) {
      results {
        id name organizationName statusId
        location { name }
        activePublicOnDateUtc pausedOnDateUtc closedOnDateUtc allowsRemote
      }
    }
  }
}"""
BRANDING = """query GetOrgBranding($orgPath: String) {
  jobSeekerSiteUnauthenticated {
    findBranding(orgPath: $orgPath) { orgId }
  }
}"""
DETAIL = """query GetJobPosting($id: ID!) {
  jobSeekerSiteUnauthenticated {
    jobPostingById(jobPostingId: $id) { id description }
  }
}"""


def _query(query: str, variables: dict) -> dict:
    r = http.post(GRAPHQL, json={"query": query, "variables": variables})
    r.raise_for_status()
    data = r.json() or {}
    if data.get("errors"):
        raise RuntimeError(f"red rover: {data['errors'][0].get('message')}")
    return (data.get("data") or {}).get("jobSeekerSiteUnauthenticated") or {}


def _detail(url: str) -> dict:
    """The text of one posting. {} when it cannot be read."""
    try:
        got = _query(DETAIL, {"id": url.rstrip("/").split("/")[-1]})
        job = got.get("jobPostingById") or {}
    except Exception:  # one posting failing is not a failed board
        return {}
    text = clean_html(job.get("description"))
    return {"description": text} if text else {}


def _open(j: dict, now: str) -> bool:
    """Published, not closed, and not paused yet (a pause date in the future
    is the posting's closing date)."""
    paused = j.get("pausedOnDateUtc") or ""
    return (
        j.get("statusId") == "PUBLISHED"
        and not j.get("closedOnDateUtc")
        and not (paused and paused <= now)
    )


class RedRover(Vendor):
    name = "redrover"
    label = "Red Rover K12"
    example = "cvsd"
    hint = (
        "It is the part after /org/ in the careers URL: "
        "jobs.redroverk12.com/org/<id or path>."
    )
    public_url_tpl = "https://jobs.redroverk12.com/org/{board}"
    cdx_queries = ((HOST, "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST or len(segs) < 2 or segs[0] != "org":
            return None
        return segs[1].lower() if valid_slug(segs[1]) else None

    def _org_id(self, board: str) -> str:
        if board.isdigit():
            return board
        found = _query(BRANDING, {"orgPath": board}).get("findBranding")
        if not found or not found.get("orgId"):
            raise BoardGone(board)
        return str(found["orgId"])

    def fetch(self, board, previous=None):
        org = self._org_id(board)
        got = _query(SEARCH, {"search": {"orgId": org}})
        rows = (got.get("jobPostingSearch") or {}).get("results") or []
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        listed = []
        for j in rows:
            if not j.get("id") or not _open(j, now):
                continue
            where = (j.get("location") or {}).get("name") or ""
            if j.get("allowsRemote"):
                where = f"Remote {where}".strip()
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(j.get("name") or "").strip(),
                    company=(j.get("organizationName") or "").strip() or board,
                    location=where,
                    url=f"https://{HOST}/org/{board}/opening/{j['id']}",
                    posted_at=j.get("activePublicOnDateUtc") or "",
                )
            )
        return enrich(listed, previous, _detail)
