"""Frontline AppliTrack: https://www.applitrack.com/<district>/onlineapp/
prints every open posting, text included, as a JavaScript file of
document.write calls (jobpostings/Output.asp)."""

from __future__ import annotations

import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, Vendor, valid_slug
from .detail import text

HOSTS = ("applitrack.com", "www.applitrack.com")
WRITE = re.compile(r"document\.write\('((?:[^'\\]|\\.)*)'\);")
POSTING = re.compile(r"<ul class='postingsList' id='p\d+[^']*'>")
TITLE = re.compile(r"<td id='wrapword'[^>]*>(.*?)</td>", re.S)
JOB_ID = re.compile(r"JobID:\s*(\d+)")
FIELD = re.compile(
    r"<li><span class=['\"]label['\"]\s*>\s*([^<:]*?):?\s*</span>"
    r"<br/>(?:&nbsp;?)*\s*(.*?)</li>",
    re.S,
)
INFO = re.compile(
    r"<span id='DescriptionText\d+_'[^>]*>(.*?)</span><br />", re.S
)
ORG = re.compile(r"opportunity I found at (.*?)\. The position is")
# what the field list already says elsewhere, or is only a header
SKIP = frozenset({"position type", "date posted", "location"})


def unwrap(js: str) -> str:
    """The HTML the script writes."""
    html = "".join(WRITE.findall(js))
    return re.sub(
        r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), html
    )


class AppliTrack(Vendor):
    name = "applitrack"
    label = "Frontline AppliTrack"
    example = "avonlake"
    hint = (
        "It is the district name in the URL: "
        "applitrack.com/<district>/onlineapp/."
    )
    public_url_tpl = (
        "https://www.applitrack.com/{board}/onlineapp/default.aspx?all=1"
    )
    cdx_queries = (("www.applitrack.com", "domain"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS or len(segs) < 2:
            return None
        if segs[1].lower() != "onlineapp" or not valid_slug(segs[0]):
            return None
        return segs[0].lower()

    @staticmethod
    def _fields(block: str) -> dict[str, str]:
        out = {}
        for label, value in FIELD.findall(block):
            out[unescape(label).strip().lower()] = text(value)
        return out

    def fetch(self, board):
        r = http.get(
            f"https://www.applitrack.com/{board}/OnlineApp/JobPostings/"
            "Output.asp",
            params={"all": 1},
            timeout=120,
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        html = unwrap(r.content.decode("cp1252", "replace"))
        if "AppliTrackOutput" not in html:
            raise SoftBlocked(f"{board}: no AppliTrack output")
        blocks = POSTING.split(html)[1:]
        out = []
        for b in blocks:
            title, job_id = TITLE.search(b), JOB_ID.search(b)
            if not title or not job_id:
                continue
            fields = self._fields(b)
            info = INFO.search(b)
            parts = [
                f"{k.capitalize()}: {v}"
                for k, v in fields.items()
                if v and k not in SKIP
            ]
            body = clean_html(info.group(1)) if info else ""
            org = ORG.search(b)
            where = fields.get("location", "")
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=text(title.group(1)),
                    company=unescape(org.group(1)).strip()
                    if org
                    else fields.get("district") or board,
                    location=where,
                    url=(
                        f"https://www.applitrack.com/{board}/onlineapp/"
                        f"default.aspx?all=1&AppliTrackJobId={job_id.group(1)}"
                        "&AppliTrackLayoutMode=detail&AppliTrackViewPosting=1"
                    ),
                    posted_at=fields.get("date posted", ""),
                    description="\n\n".join(
                        x for x in ("\n".join(parts), body) if x
                    ),
                )
            )
        return out
