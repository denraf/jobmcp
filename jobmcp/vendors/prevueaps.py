"""PrevueAPS (Canadian public-sector hiring): https://<slug>.prevueaps.ca runs
the ApplicantPro engine, so the list, the paging and the posting pages are
read the same way. A tenant that is gone is redirected to /notset.php."""

from __future__ import annotations

from .. import http
from .applicantpro import _Engine
from .base import BoardGone, SoftBlocked


class PrevueAPS(_Engine):
    name = "prevueaps"
    label = "PrevueAPS"
    example = "medicinehat"
    hint = "It is the subdomain: <slug>.prevueaps.ca."
    public_url_tpl = "https://{board}.prevueaps.ca/jobs/"
    base_domains = ("prevueaps.ca",)

    def fetch(self, board, previous=None):
        try:
            return super().fetch(board, previous)
        except SoftBlocked:
            r = http.get(f"https://{board}.prevueaps.ca/jobs/")
            if "/notset.php" in (getattr(r, "url", "") or ""):
                raise BoardGone(board)
            raise
