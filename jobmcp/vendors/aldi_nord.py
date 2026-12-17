"""ALDI Nord: the career sites of www.aldi-nord.de and of ALDI Nord's other
countries, as one board, "aldi-nord".

All the sites (de, nl, be, lu, fr, es, pt, pl) run the same site software and
answer the same public JSON API that their own job search page calls:
POST /api/job/hr/query lists postings, GET /api/job/hr/<id> gives the text of
one. The list API's "page" is cumulative (page N returns the first 10*N
postings), so one list call per country, asking for the last page, is enough.
Only postings not seen before have their text fetched, a few hundred per run,
so the board fills in over several syncs."""

from __future__ import annotations

import re
from datetime import date

from .. import http
from ..models import Job, clean_html
from .base import SoftBlocked, Vendor
from .detail import enrich

ALDI_MIN_INTERVAL = 1.0
# country host -> (locale of the list API, path of the posting pages)
SITES = {
    "www.aldi-nord.de": ("de-DE", "/karriere/detail"),
    "www.aldi.nl": ("nl-NL", "/carriere/detail"),
    "www.aldi.be": ("nl-BE", "/jobs/detail"),
    "www.aldi.lu": ("fr-LU", "/jobs/detail"),
    "www.aldi.fr": ("fr-FR", "/carriere/detail"),
    "www.aldi.es": ("es-ES", "/empleo/detail"),
    "www.aldi.pt": ("pt-PT", "/carreira/detail"),
    "www.aldi.pl": ("pl-PL", "/praca/detail"),
}
PAGE = 10  # postings per "page" of the list API
MAX_POSTINGS = 8000  # per country; a sanity cap on the one big answer
POSTING = re.compile(r"/detail/[^/?#]*?-(\d{4,})\.html")
DETAIL_PER_RUN = 300
DETAIL_THREADS = 2

# One gate for all ALDI hosts: every request to them is spaced out together.
GATE = http.Gate(
    "aldi",
    min_interval=ALDI_MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _query(page: int, locale: str) -> dict:
    return {
        "careerLevelIds": [],
        "jobTypeParams": {"jobTypeIds": []},
        "jobCategoryIds": [],
        "title": "",
        "location": {"searchPhrase": ""},
        "page": page,
        "locale": locale,
    }


def _place(p: dict) -> str:
    names = []
    for loc in p.get("locations") or []:
        bits = [loc.get("city"), loc.get("region"), loc.get("country")]
        name = ", ".join(str(b).strip() for b in bits if b and str(b).strip())
        if name and name not in names:
            names.append(name)
    return " / ".join(names)


def _open(p: dict, today: str) -> bool:
    until = str(p.get("onlineUntil") or "")
    return not until or until >= today


def posting_detail(url: str) -> dict:
    """Detail fetcher for `enrich`: the text of one posting. One that fails
    is skipped this run and tried again next time."""
    m = POSTING.search(url)
    host = Vendor.split(url)[0]
    if not m or host not in SITES:
        return {}
    try:
        r = http.get(
            f"https://{host}/api/job/hr/{m.group(1)}", retries=2, gate=GATE
        )
        if r.status_code != 200:
            return {}
        d = r.json() or {}
        parts = []
        for label, body in (
            ("jobDutiesLabel", "jobDuties"),
            ("jobRequirementsLabel", "jobRequirements"),
            ("freeTextLabel", "freeText"),
        ):
            text = clean_html(d.get(body))
            if text:
                head = str(d.get(label) or "").strip()
                parts.append(f"{head}\n{text}" if head else text)
        return {"description": "\n\n".join(parts)} if parts else {}
    except Exception:
        return {}


class AldiNord(Vendor):
    name = "aldi-nord"
    heavy = True
    label = "ALDI Nord"
    example = "aldi-nord"
    hint = (
        "There is one board for all of ALDI Nord's career sites "
        "(Germany, Netherlands, Belgium, Luxembourg, France, Spain, "
        "Portugal, Poland): use aldi-nord."
    )
    public_url_tpl = "https://www.aldi-nord.de/karriere/jobs.html"
    cdx_queries = tuple(
        (f"{h}{path}/", "prefix") for h, (_, path) in SITES.items()
    )
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        site = SITES.get(host)
        if not site:
            return None
        path = "/" + "/".join(segs)
        ok = path.startswith(site[1] + "/") and POSTING.search(path)
        return "aldi-nord" if ok else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "aldi-nord":
            raise ValueError(
                f"{slug!r} is not a valid ALDI Nord board. {self.hint}"
            )
        return "aldi-nord"

    def _country(self, host: str, locale: str, path: str) -> list[dict]:
        api = f"https://{host}/api/job/hr/query"
        r = http.post(api, json=_query(1, locale), retries=2, gate=GATE)
        r.raise_for_status()
        first = r.json() or {}
        total = int(first.get("total") or 0)
        if total <= 0:
            return []
        rows = first.get("results") or []
        if total > len(rows) and total <= MAX_POSTINGS:
            pages = -(-total // PAGE)
            r = http.post(
                api, json=_query(pages, locale), retries=2, gate=GATE
            )
            r.raise_for_status()
            rows = (r.json() or {}).get("results") or []
        if not rows:
            raise SoftBlocked(f"{host}: {total} postings counted, none given")
        return rows

    def fetch(self, board, previous=None):
        today = date.today().isoformat()
        listed, seen = [], set()
        for host, (locale, path) in SITES.items():
            for p in self._country(host, locale, path):
                pid = str(p.get("postingId") or "")
                if not pid or pid in seen or not _open(p, today):
                    continue
                seen.add(pid)
                slug = p.get("slugTitle") or "job"
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(p.get("title") or "").strip(),
                        company="ALDI Nord",
                        location=_place(p),
                        url=f"https://{host}{path}/{slug}-{pid}.html",
                        posted_at=str(p.get("onlineFrom") or ""),
                    )
                )
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return enrich(
            listed,
            previous,
            posting_detail,
            per_run=DETAIL_PER_RUN,
            threads=DETAIL_THREADS,
        )
