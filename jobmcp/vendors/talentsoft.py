"""Talentsoft (Cegid): https://<slug>.talent-soft.com. The RSS export
/handlers/offerRss.ashx carries the text of the 20 newest postings; older ones
are only on the paged list (/offre-de-emploi/liste-offres.aspx, 10 a page) and
on their own page, whose text is read for postings not seen before."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from html import unescape
from urllib.parse import parse_qs, urljoin, urlsplit

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SoftBlocked, SubdomainVendor
from .detail import div_inner, enrich, text

CARD = re.compile(
    r'<a[^>]*\bts-offer-card__title-link\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>'
    r".*?<ul[^>]*\bts-offer-card-content__list\b[^>]*>(.*?)</ul>",
    re.S | re.I,
)
LI = re.compile(r"<li[^>]*>(.*?)</li>", re.S | re.I)
OFFER_ID = re.compile(r"_(\d+)\.aspx", re.I)
DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
MAX_PAGES = 60
BODY = re.compile(r"ts-offer-details-content")


def offer_id(url: str) -> str:
    q = parse_qs(urlsplit(url).query)
    for k, v in q.items():
        if k.lower() == "idoffre":
            return v[0]
    m = OFFER_ID.search(urlsplit(url).path)
    return m.group(1) if m else ""


class Talentsoft(SubdomainVendor):
    name = "talentsoft"
    label = "Talentsoft"
    example = "printemps-career"
    hint = "It is the subdomain: <slug>.talent-soft.com."
    public_url_tpl = "https://{board}.talent-soft.com"
    base_domains = ("talent-soft.com",)
    uses_previous = True

    @staticmethod
    def parse_rss(content: bytes) -> list[Job]:
        out = []
        for item in ET.fromstring(content).iter("item"):
            title = (item.findtext("title") or "").strip()
            title = re.sub(r"^\d{4}-\d+\s+-\s+", "", title)
            cats = [(c.text or "").strip() for c in item.findall("category")]
            pub = (item.findtext("pubDate") or "").strip()
            out.append(
                Job(
                    vendor="talentsoft",
                    board="",
                    title=title,
                    company="",
                    location=cats[-1] if cats else "",
                    url=(item.findtext("link") or "").strip(),
                    posted_at=pub,
                    description=clean_html(item.findtext("description")),
                )
            )
        return out

    @staticmethod
    def parse_list(html: str, base: str) -> list[tuple[str, str, str, str]]:
        """[(url, title, date, location)] of one page of the list."""
        out = []
        for href, title, meta in CARD.findall(html):
            cells = [text(c) for c in LI.findall(meta)]
            date = next((c for c in cells if DATE.match(c)), "")
            m = DATE.match(date)
            iso = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""
            rest = [c for c in cells if c and c != date and "Réf" not in c]
            out.append(
                (
                    urljoin(base, unescape(href)),
                    text(title),
                    iso,
                    rest[-1] if rest else "",
                )
            )
        return out

    @staticmethod
    def detail(url: str) -> dict:
        try:
            r = http.get(url, retries=2)
            if r.status_code != 200:
                return {}
            body = clean_html(div_inner(r.text, BODY))
            return {"description": body} if body else {}
        except Exception:  # one page failing is not a failed board
            return {}

    def fetch(self, board, previous=None):
        origin = f"https://{board}.talent-soft.com"
        r = http.get(f"{origin}/handlers/offerRss.ashx")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        head = r.text.lstrip()[:200].lower()
        if "<rss" not in head and "<?xml" not in head:
            if "access denied" in head:
                raise SoftBlocked(board)
            raise BoardGone(board)
        rss = {}
        for j in self.parse_rss(r.content):
            j.board, j.company = board, board
            rss[offer_id(j.url)] = j
        listed, seen = [], set()
        for page in range(1, MAX_PAGES + 1):
            r = http.get(
                f"{origin}/offre-de-emploi/liste-offres.aspx",
                params={"page": page, "LCID": 1036},
            )
            if r.status_code in (404, 410):
                break
            r.raise_for_status()
            rows = [
                x
                for x in self.parse_list(r.text, origin)
                if offer_id(x[0]) not in seen
            ]
            if not rows:
                break  # past the last page the list repeats itself
            for url, title, date, where in rows:
                oid = offer_id(url)
                seen.add(oid)
                j = rss.get(oid)
                if j is None:
                    j = Job(
                        vendor=self.name,
                        board=board,
                        title=title,
                        company=board,
                        location=where,
                        url=url,
                        posted_at=date,
                    )
                else:
                    j.location = j.location or where
                listed.append(j)
        for oid, j in rss.items():  # in the RSS but not on the list pages
            if oid not in seen:
                listed.append(j)
        return enrich(listed, previous, self.detail)
