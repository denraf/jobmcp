"""Higher CandidatePortal: https://<slug>.uhigher.com is a single-page app
over api.uhigher.com. The tenant's landing-page record gives its numeric id,
and /api/v1/jobs_and_alternative_jobs?company=<id> lists its active
postings with their text (the request the app itself makes)."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor

API = "https://api.uhigher.com/api/v1"
PAGE = 100
NOT_BOARDS = frozenset({"wcs", "docs", "higherjobs"})
LANGS = ("en", "sv", "no", "da", "fi", "de")


def _name(d) -> str:
    """A translated label ({'sv': ..., 'en': ...}) as one string."""
    if isinstance(d, dict):
        for k in ("en", "sv"):
            if d.get(k):
                return str(d[k])
        return next((str(v) for v in d.values() if v), "")
    return str(d or "")


class Uhigher(SubdomainVendor):
    name = "uhigher"
    label = "Higher CandidatePortal"
    example = "ica"
    hint = "It is the subdomain: <slug>.uhigher.com."
    public_url_tpl = "https://{board}.uhigher.com/jobs"
    base_domains = ("uhigher.com",)

    def board_from_url(self, url):
        board = super().board_from_url(url)
        return None if board in NOT_BOARDS else board

    def fetch(self, board):
        r = http.get(f"{API}/companies/context/company_landing_page/{board}")
        if r.status_code in (400, 404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        rows = (r.json() or {}).get("data") or []
        if not rows:
            raise BoardGone(board)
        cid, company = rows[0].get("id"), rows[0].get("name") or board
        out, page = [], 1
        while True:
            r = http.get(
                f"{API}/jobs_and_alternative_jobs",
                params={
                    "company": cid,
                    "status": "active",
                    "publishOnHigher": 1,
                    "limit": PAGE,
                    "page": page,
                },
            )
            r.raise_for_status()
            data = r.json() or {}
            for j in data.get("data") or []:
                if j.get("status") not in (None, "active"):
                    continue
                kind = (
                    "alternative-job" if j.get("isAlternativeJob") else "job"
                )
                out.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(j.get("jobTitle") or "").strip(),
                        company=(j.get("company") or {}).get("name")
                        or company,
                        location=_name(
                            (j.get("jobLocation") or {}).get("name")
                        ),
                        url=(
                            f"https://{board}.uhigher.com/en/job-details"
                            f"?{kind}={j.get('guid')}"
                        ),
                        posted_at="",
                        description=clean_html(
                            j.get("jobDescription")
                            or j.get("shortJobDescription")
                        ),
                    )
                )
            n = len(data.get("data") or [])
            if not n or page * (data.get("perPage") or PAGE) >= (
                data.get("total") or 0
            ):
                return out
            page += 1
