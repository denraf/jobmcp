"""We Recruit: https://careers.werecruit.io/<lang>/<tenant> embeds the open
offers as `window.allOffers = [...]`; each offer page carries its text as
JSON-LD."""

from __future__ import annotations

import json
import re

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor, valid_slug
from .detail import enrich, get_page, json_ld_posting, ld_fields

MARK = re.compile(r"window\.allOffers\s*=\s*")
LANG = re.compile(r"^[a-z]{2}(?:-[a-z]{2})?$", re.I)
HOST = "careers.werecruit.io"


def page_detail(url: str) -> dict:
    """The offer page's JSON-LD; its script type is HTML-escaped
    (`ld&#x2B;json`), which the shared reader does not match."""
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        html = r.text.replace("ld&#x2B;json", "ld+json")
        it = json_ld_posting(html)
        d = ld_fields(it) if it else {}
        d.pop("company", None)  # that is the subsidiary, not the company
        return d
    except Exception:  # one offer page failing is not a failed board
        return {}


class WeRecruit(Vendor):
    name = "werecruit"
    label = "We Recruit"
    example = "idiap"
    hint = (
        "It is the last part of the careers URL: "
        "careers.werecruit.io/en/<slug>."
    )
    public_url_tpl = "https://careers.werecruit.io/en/{board}"
    cdx_queries = (("careers.werecruit.io", "domain"),)
    uses_previous = True

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST or not segs:
            return None
        if LANG.match(segs[0]):
            segs = segs[1:]
        if not segs or not valid_slug(segs[0]):
            return None
        return segs[0].lower()

    @staticmethod
    def offers(html: str) -> list | None:
        m = MARK.search(html)
        if not m:
            return None
        try:
            obj, _ = json.JSONDecoder().raw_decode(html, m.end())
        except ValueError:
            return None
        return obj if isinstance(obj, list) else None

    @staticmethod
    def _title(o: dict) -> str:
        t = o.get("TitleTranslated")
        if not t:
            names = o.get("Title") or {}
            lang = (o.get("DefaultLanguage") or "").lower()
            t = names.get(lang) or next(iter(names.values()), "")
        return str(t).strip()

    def fetch(self, board, previous=None):
        html = get_page(f"https://{HOST}/en/{board}", board)
        offers = self.offers(html)
        if offers is None:
            # a tenant that does not exist answers 404 (BoardGone above);
            # a page without the list is a page we did not understand
            raise SoftBlocked(f"{board}: no offer list in the page")
        listed = []
        for o in offers:
            url = (o.get("Url") or "").strip()
            if not url:
                continue
            where = ", ".join(
                dict.fromkeys(
                    p
                    for p in (o.get("Address_City"), o.get("Address_State"))
                    if p
                )
            )
            listed.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=self._title(o),
                    company=o.get("Company_Name") or board,
                    location=where,
                    url=url,
                    posted_at=str(o.get("PublicationStartDate") or ""),
                )
            )
        return enrich(listed, previous, page_detail)
