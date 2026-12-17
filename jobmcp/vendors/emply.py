"""Emply: https://<tenant>.career.emply.com answers the page's own
`/api/integration/vacancy/get-page` with the vacancies and their text."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, SubdomainVendor

PAGE = 100
MAX_PAGES = 50


class Emply(SubdomainVendor):
    name = "emply"
    label = "Emply"
    example = "peak-wind"
    hint = "It is the subdomain: <slug>.career.emply.com."
    public_url_tpl = "https://{board}.career.emply.com"
    base_domains = ("career.emply.com",)

    @staticmethod
    def _translation(v: dict) -> dict:
        langs = v.get("translations") or []
        return langs[0] if langs else {}

    def fetch(self, board):
        host = f"https://{board}.career.emply.com"
        vacancies, total = [], None
        for page in range(MAX_PAGES):
            r = http.post(
                f"{host}/api/integration/vacancy/get-page",
                json={"offset": len(vacancies), "count": PAGE, "filters": []},
            )
            if r.status_code in (404, 410):
                raise BoardGone(board)
            r.raise_for_status()
            try:
                data = r.json()
                batch = data["vacancies"]
            except (ValueError, KeyError, TypeError):
                raise BoardGone(board) from None  # the site's front page
            vacancies += batch
            total = data.get("count") or 0
            if not batch or len(vacancies) >= total:
                break
        out = []
        for v in vacancies:
            if v.get("talentPool"):  # the open application, not a job
                continue
            tr = self._translation(v)
            if v.get("externalCseAdLink") or v.get("directLink"):
                url = v.get("externalCseAdLink") or v["directLink"]
            else:
                url = f"{host}/ad/{v['titleAsUrl']}/{v['shortId']}"
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(tr.get("title") or v.get("title") or "").strip(),
                    company=board,
                    location=(v.get("location") or "").strip(" ,"),
                    url=url,
                    posted_at=str(v.get("published") or ""),
                    description=clean_html(tr.get("content")),
                )
            )
        return out
