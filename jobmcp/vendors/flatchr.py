"""Flatchr: https://careers.flatchr.io/company/<slug>.json lists the open
postings of a company with their full text."""

from __future__ import annotations

from .. import http
from ..models import Job, clean_html
from .base import BoardGone, Vendor, valid_slug

HOST = "careers.flatchr.io"
LANGS = frozenset({"fr", "en", "es", "de", "nl", "it", "pt"})


class Flatchr(Vendor):
    name = "flatchr"
    label = "Flatchr"
    example = "flatchr"
    hint = (
        "It is the last part of the careers URL: "
        "careers.flatchr.io/company/<slug>."
    )
    public_url_tpl = "https://careers.flatchr.io/company/{board}"
    cdx_queries = (("careers.flatchr.io", "domain"),)

    def board_from_url(self, url):
        host, segs, _ = self.split(url)
        if host != HOST:
            return None
        if segs and segs[0] in LANGS:
            segs = segs[1:]
        if len(segs) < 2 or segs[0] != "company":
            return None
        slug = segs[1].removesuffix(".json")
        return slug.lower() if valid_slug(slug) else None

    @staticmethod
    def _location(v: dict) -> str:
        a = v.get("address")
        if not isinstance(a, dict):
            return ""
        parts = [a.get("locality"), a.get("country")]
        return ", ".join(dict.fromkeys(p for p in parts if p))

    @staticmethod
    def _description(v: dict) -> str:
        parts = [clean_html(v.get(k)) for k in ("description", "mission")]
        parts.append(clean_html(v.get("profile")))
        text = "\n\n".join(p for p in parts if p)
        if v.get("show_salary") and v.get("salary"):
            top = v.get("salary_max")
            span = f"{v['salary']}-{top}" if top else f"{v['salary']}"
            pay = f"Salary: {span} {v.get('currency') or ''}".strip()
            text = f"{text}\n\n{pay}" if text else pay
        return text

    def fetch(self, board):
        r = http.get(f"https://{HOST}/company/{board}.json")
        if r.status_code in (404, 410):
            raise BoardGone(board)
        r.raise_for_status()
        try:
            items = r.json().get("items") or []
        except ValueError:  # a 200 "not found" page: no such company
            raise BoardGone(board) from None
        out = []
        for it in items:
            v = it.get("vacancy") or {}
            if not it.get("published") or not v.get("slug"):
                continue
            company = (v.get("company") or {}).get("name") or board
            out.append(
                Job(
                    vendor=self.name,
                    board=board,
                    title=(v.get("title") or "").strip(),
                    company=company.strip(),
                    location=self._location(v),
                    url=f"https://{HOST}/vacancy/{v['slug']}",
                    posted_at=str(v.get("start_date") or ""),
                    description=self._description(v),
                )
            )
        return out
