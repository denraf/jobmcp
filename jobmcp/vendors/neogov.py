"""NEOGOV (governmentjobs.com / schooljobs.com):
https://www.governmentjobs.com/careers/<agency>?page=N is the agency's
listing, 20 postings a page (an agency of the other site is redirected to its
own). The text is on each posting's page as JSON-LD."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from .. import http
from .base import BoardGone, SoftBlocked, Vendor, valid_slug
from .detail import (
    enrich,
    jobs_of,
    json_ld_posting,
    ld_fields,
    text,
)

HOSTS = (
    "governmentjobs.com",
    "www.governmentjobs.com",
    "schooljobs.com",
    "www.schooljobs.com",
)
NOT_BOARDS = {"home", "applications", "error", "account", "jobs"}
MAX_PAGES = 100
EXTRA_SWEEPS = 2
XHR = {"X-Requested-With": "XMLHttpRequest"}
ITEM = re.compile(r"<li class=\"list-item\"[^>]*data-job-id=\"(\d+)\"")
LINK = re.compile(
    r"<a [^>]*href=\"(/careers/[^\"/]+/jobs/\d+[^\"]*)\"[^>]*>(.*?)</a>", re.S
)
META = re.compile(r"<ul class=\"list-meta\">\s*<li>(.*?)</li>", re.S)
TOTAL = re.compile(r"id=\"job-postings-number\">\s*([\d,]+)")


def detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        # the script type is HTML-escaped: type="application/ld&#x2B;json"
        it = json_ld_posting(r.text.replace("ld&#x2B;json", "ld+json"))
        return ld_fields(it) if it else {}
    except Exception:  # one posting page failing is not a failed board
        return {}


class Neogov(Vendor):
    name = "neogov"
    label = "NEOGOV"
    example = "ventura"
    hint = (
        "It is the agency in the careers URL: "
        "governmentjobs.com/careers/<agency> (or schooljobs.com/careers/"
        "<agency>)."
    )
    public_url_tpl = "https://www.governmentjobs.com/careers/{board}"
    cdx_queries = (
        ("governmentjobs.com", "domain"),
        ("schooljobs.com", "domain"),
    )
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host not in HOSTS or len(segs) < 2 or segs[0] != "careers":
            return None
        agency = segs[1].lower()
        if agency in NOT_BOARDS or not valid_slug(agency):
            return None
        return agency

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str]]:
        seen, out = set(), []
        for chunk in ITEM.split(html)[2::2]:
            chunk = chunk.split('<div class="share-container"', 1)[0]
            m = LINK.search(chunk)
            if not m:
                continue
            url = urljoin(base, m.group(1))
            if url in seen:
                continue
            seen.add(url)
            meta = META.search(chunk)
            out.append(
                (url, text(m.group(2)), text(meta.group(1)) if meta else "")
            )
        return out

    def page(self, board: str, n: int, host: str = "www.governmentjobs.com"):
        r = http.get(
            f"https://{host}/careers/{board}?page={n}&sort=PostingDate",
            headers=XHR,
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        # an unknown agency is sent to the site's home page
        if getattr(r, "url", ""):
            path = urlsplit(r.url).path.lower()
            if not path.startswith(f"/careers/{board}"):
                raise BoardGone(board)
        return r

    def fetch(self, board, previous=None):
        r = self.page(board, 1)
        # the other site's agencies are redirected, and the redirect drops
        # ?page: ask that site for the next pages
        host = (
            urlsplit(getattr(r, "url", "") or "").netloc
            or "www.governmentjobs.com"
        )
        if host != "www.governmentjobs.com":  # page 1 came unsorted
            r = self.page(board, 1, host)
        base = (
            r.url
            if getattr(r, "url", "")
            else "https://www.governmentjobs.com/"
        )
        total = TOTAL.search(r.text)
        rows = self.parse_list(r.text, base)
        if not total:
            raise SoftBlocked(f"{board}: not a NEOGOV listing")
        want = int(total.group(1).replace(",", ""))
        if want and not rows:
            raise SoftBlocked(f"{board}: listing has no postings")
        size = max(1, len(rows))
        seen = {u for u, _, _ in rows}
        last = min(MAX_PAGES, -(-want // size))
        # postings posted the same day come in no fixed order, so a page
        # can repeat what another had: walk the pages again for what is
        # missing, a couple of times at most
        for sweep in range(EXTRA_SWEEPS + 1):
            for n in range(2 if sweep == 0 else 1, last + 1):
                if len(seen) >= want:
                    break
                more = self.parse_list(self.page(board, n, host).text, base)
                fresh = [x for x in more if x[0] not in seen]
                seen.update(u for u, _, _ in fresh)
                rows += fresh
            if len(seen) >= want:
                break
        return enrich(jobs_of(self.name, board, rows), previous, detail)
