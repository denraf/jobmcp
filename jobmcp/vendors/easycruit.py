"""EasyCruit: https://<tenant>.easycruit.com/export/xml/vacancy/list.xml
lists the open vacancies; their text is on each vacancy's own page."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor
from .detail import div_inner, enrich

NS = "{urn:EasyCruit}"


def _detail(url: str) -> dict:
    try:
        r = http.get(url, retries=2)
        if r.status_code != 200:
            return {}
        body = div_inner(
            r.content.decode("utf-8", "replace"), 'class="jd-description"'
        )
        text = clean_html(body)
        return {"description": text} if text else {}
    except Exception:  # one page failing is not a failed board
        return {}


class EasyCruit(SubdomainVendor):
    name = "easycruit"
    label = "EasyCruit"
    example = "eviny"
    hint = "It is the subdomain: <slug>.easycruit.com."
    public_url_tpl = "https://{board}.easycruit.com"
    base_domains = ("easycruit.com",)
    uses_previous = True

    def fetch(self, board, previous=None):
        r = http.get(
            f"https://{board}.easycruit.com/export/xml/vacancy/list.xml"
        )
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            raise BoardGone(board) from None
        out = []
        for v in root.iter(f"{NS}Vacancy"):
            ver = v.find(f"{NS}Versions/{NS}Version")
            dept = v.find(f"{NS}Departments/{NS}Department")
            url = dept.findtext(f"{NS}VacancyURL") if dept is not None else ""
            if ver is None or not url:
                continue
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(ver.findtext(f"{NS}Title") or "").strip(),
                    company=(
                        ver.findtext(f"{NS}AlternativeCompanyName")
                        or dept.findtext(f"{NS}Name")
                        or board
                    ).strip(),
                    location=(ver.findtext(f"{NS}Location") or "").strip(),
                    url=url.strip(),
                    posted_at=v.get("date_start") or "",
                )
            )
        return enrich(out, previous, _detail)
