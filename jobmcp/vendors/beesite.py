"""BeeSite (milch & zucker): every employer portal answers a keyless JSON
search at https://<tenant>.app.beesite.de/search?data=<json>, 100 postings to
the page. Some tenants put the text in the search result; for the others the
posting's own page (on the employer's domain) carries it as JSON-LD."""

from __future__ import annotations

import json
import re
from html import unescape

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import enrich, ld_fields

DOMAIN = "app.beesite.de"
PAGE = 100
MAX_PAGES = 100
LD = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.S | re.I,
)


def page_detail(url: str) -> dict:
    """The text of a posting page. Some portals put a stray word before the
    JSON-LD and escape the HTML of the description, so neither the shared
    parser nor clean_html alone reads them."""
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        for m in LD.finditer(r.text):
            body = m.group(1)
            start = min(
                (i for i in (body.find("["), body.find("{")) if i >= 0),
                default=-1,
            )
            if start < 0:
                continue
            try:
                data = json.loads(body[start:], strict=False)
            except ValueError:
                continue
            for it in data if isinstance(data, list) else [data]:
                if isinstance(it, dict) and it.get("@type") == "JobPosting":
                    desc = it.get("description")
                    if isinstance(desc, str) and "&lt;" in desc:
                        it = {**it, "description": unescape(desc)}
                    return ld_fields(it)
    except Exception:  # one posting page failing is not a failed board
        pass
    return {}


class BeeSite(SubdomainVendor):
    name = "beesite"
    label = "BeeSite"
    example = "porsche-beesite-production-gjb"
    hint = (
        "It is the subdomain of the portal's search host: "
        "<slug>.app.beesite.de (the employer's own domain is not it)."
    )
    public_url_tpl = "https://{board}.app.beesite.de/index.php?ac=start"
    base_domains = (DOMAIN,)
    uses_previous = True

    @staticmethod
    def _location(d: dict) -> str:
        parts = []
        for loc in d.get("PositionLocation") or []:
            bits = [loc.get("CityName"), loc.get("CountryName")]
            parts.append(", ".join(b for b in bits if b))
        return " / ".join(dict.fromkeys(p for p in parts if p))

    @staticmethod
    def _description(d: dict) -> str:
        parts = []
        for block in d.get("PositionFormattedDescription") or []:
            for key in ("Content", "Tasks", "Qualifications"):
                body = clean_html(block.get(key))
                if body:
                    parts.append(body)
        return "\n\n".join(parts)

    def fetch(self, board, previous=None):
        host = f"{board}.{DOMAIN}"
        listed, seen = [], set()
        for page in range(MAX_PAGES):
            q = {
                "LanguageCode": "EN",
                "SearchParameters": {
                    "FirstItem": page * PAGE + 1,
                    "CountItem": PAGE,
                },
            }
            r = http.get(
                f"https://{host}/search", params={"data": json.dumps(q)}
            )
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            res = r.json().get("SearchResult") or {}
            items = res.get("SearchResultItems") or []
            for it in items:
                d = it.get("MatchedObjectDescriptor") or {}
                url = (d.get("PositionURI") or "").strip()
                if not url or url in seen:
                    continue
                seen.add(url)
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(d.get("PositionTitle") or "").strip(),
                        company=(d.get("ParentOrganizationName") or "").strip()
                        or board,
                        location=self._location(d),
                        url=url,
                        posted_at=d.get("PublicationStartDate") or "",
                        description=self._description(d),
                    )
                )
            if len(items) < PAGE:
                break
        else:
            raise SoftBlocked(f"{board}: no end to the listing")
        return enrich(listed, previous, page_detail)
