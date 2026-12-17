"""InHire: https://<slug>.inhire.app/vagas is a single-page app over
api.inhire.app/job-posts/public/pages, which names the tenant in an
`X-Tenant` header (the slug; nothing secret). The list has the titles; the
same endpoint with a job id has its text."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor
from .detail import enrich

API = "https://api.inhire.app/job-posts/public/pages"
NOT_BOARDS = frozenset({"api", "files", "www", "app"})


def job_detail(board: str, job_id: str) -> dict:
    try:
        r = http.get(f"{API}/{job_id}", headers={"X-Tenant": board}, retries=2)
        if r.status_code != 200:
            return {}
        d = r.json() or {}
        out = {
            "description": clean_html(d.get("description")),
            "posted_at": d.get("publishedAt") or d.get("createdAt") or "",
            "company": d.get("tenantName") or "",
        }
        return {k: v for k, v in out.items() if v}
    except Exception:  # one posting failing is not a failed board
        return {}


class InHire(SubdomainVendor):
    name = "inhire"
    label = "InHire"
    example = "riachuelo"
    hint = "It is the subdomain: <slug>.inhire.app."
    public_url_tpl = "https://{board}.inhire.app/vagas"
    base_domains = ("inhire.app",)
    uses_previous = True

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    def fetch(self, board, previous=None):
        r = http.get(API, headers={"X-Tenant": board})
        if r.status_code in (400, 404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        data = r.json() or {}
        company = data.get("tenantName") or board
        jobs = []
        for p in data.get("jobsPage") or []:
            if p.get("status") not in (None, "published"):
                continue
            jid = p.get("jobId")
            if not jid:
                continue
            where = p.get("location") or ""
            if p.get("workplaceType") == "Remote" and "emot" not in where:
                where = f"Remote {where}".strip()
            jobs.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(p.get("displayName") or "").strip(),
                    company=company,
                    location=where,
                    url=f"https://{board}.inhire.app/vagas/{jid}",
                )
            )
        return enrich(
            jobs, previous, lambda u: job_detail(board, u.rsplit("/", 1)[-1])
        )
