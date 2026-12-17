"""AppOne (myStaffingPro): https://jobs.appone.com/<slug> is a single-page
app over https://jobs.appone.com/api/portal/v1/companyjobposts/<slug>, which
lists the open postings. The list carries no text (the posting page is a
single-page app too), so the postings have title, place and date only."""

from __future__ import annotations

from .. import http
from ..models import Job
from .base import BoardGone, Vendor, valid_slug

LIST_HOST = "jobs.appone.com"
APPLY_HOST = "apply.appone.com"


class AppOne(Vendor):
    name = "appone"
    label = "AppOne"
    example = "prairieengineers"
    hint = "It is in the portal URL: jobs.appone.com/<slug>."
    public_url_tpl = "https://jobs.appone.com/{board}"
    cdx_queries = ((LIST_HOST, "domain"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != LIST_HOST or not segs:
            return None
        if segs[0].lower() == "api":
            if segs[:3] == ["api", "portal", "v1"] and len(segs) >= 5:
                slug = segs[4]
            else:
                return None
        else:
            slug = segs[0]
        return slug.lower() if valid_slug(slug) else None

    def fetch(self, board):
        r = http.get(
            f"https://{LIST_HOST}/api/portal/v1/companyjobposts/{board}"
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        data = r.json()
        company = (data.get("companyName") or "").strip() or board
        out = []
        for p in data.get("jobPosts") or []:
            url = (p.get("jobPostUrl") or "").strip()
            if not url and p.get("jobPostId"):
                url = f"https://{APPLY_HOST}/job/{p['jobPostId']}"
            if not url:
                continue
            where = (p.get("location") or "").strip()
            if (p.get("workplaceType") or "").upper() == "REMOTE":
                where = f"Remote {where}".strip()
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(p.get("jobTitle") or "").strip(),
                    company=company,
                    location=where,
                    url=url,
                    posted_at=p.get("datePosted") or "",
                )
            )
        return out
