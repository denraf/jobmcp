"""TikTok: https://lifeattiktok.com, as one board, "tiktok".

The careers site lists its postings, text included, from a public JSON
endpoint, a hundred at a time. The "website-path" header names the site
(tiktok) and is not a credential."""

from __future__ import annotations

import re

from .. import http
from ..models import Job
from .base import SoftBlocked, Vendor

ORIGIN = "https://lifeattiktok.com"
API = "https://api.lifeattiktok.com/api/v1/public/supplier/search/job/posts"
POSTING = re.compile(r"^/(?:search|position)/(\d{6,})(?:/|$)")
HOSTS = ("lifeattiktok.com", "www.lifeattiktok.com")
PAGE = 100
MAX_PAGES = 100
MIN_INTERVAL = 1.0

GATE = http.Gate(
    "lifeattiktok.com",
    min_interval=MIN_INTERVAL,
    max_cooldown=120.0,
    trip_after=8,  # blocked, not busy: stop and retry next sync
)


def _name(d) -> str:
    d = d or {}
    return (
        d.get("en_name") or d.get("i18n_name") or d.get("name") or ""
    ).strip()


def _place(city) -> str:
    """'New York, United States of America': the city and the country, which
    is the last parent up the chain."""
    if not city:
        return ""
    names, node = [], city
    while node:
        names.append(_name(node))
        node = node.get("parent")
    names = [n for n in names if n]
    if len(names) > 2:
        names = [names[0], names[-1]]
    return ", ".join(dict.fromkeys(names))


class TikTok(Vendor):
    name = "tiktok"
    heavy = True
    label = "TikTok"
    example = "tiktok"
    hint = "There is one board for all of TikTok's postings: use tiktok."
    public_url_tpl = "https://lifeattiktok.com/search"
    cdx_queries = (
        ("lifeattiktok.com/search/", "prefix"),
        ("lifeattiktok.com/position/", "prefix"),
    )

    def board_from_url(self, url):
        host, _, _ = self.split(url)
        path = "/" + "/".join(self.split(url)[1])
        return "tiktok" if host in HOSTS and POSTING.match(path) else None

    def normalize_board(self, slug):
        if (slug or "").strip().strip("/").lower() != "tiktok":
            raise ValueError(
                f"{slug!r} is not a valid TikTok board. {self.hint}"
            )
        return "tiktok"

    def fetch(self, board, previous=None):
        listed, seen = [], set()
        for page in range(MAX_PAGES):
            r = http.post(
                API,
                json={"keyword": "", "limit": PAGE, "offset": page * PAGE},
                headers={"website-path": "tiktok"},
                retries=2,
                gate=GATE,
            )
            r.raise_for_status()
            data = r.json() or {}
            body = data.get("data")
            if data.get("code") != 0 or not isinstance(body, dict):
                raise SoftBlocked(f"{board}: unexpected answer")
            posts = body.get("job_post_list") or []
            for p in posts:
                pid = str(p.get("id") or "")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                parts = [p.get("description"), p.get("requirement")]
                listed.append(
                    Job(
                        vendor=self.name,
                        board=board,
                        title=(p.get("title") or "").strip(),
                        company="TikTok",
                        location=_place(p.get("city_info")),
                        url=f"{ORIGIN}/search/{pid}",
                        description="\n\n".join(
                            s.strip() for s in parts if s and s.strip()
                        ),
                    )
                )
            if len(posts) < PAGE or (page + 1) * PAGE >= (
                body.get("count") or 0
            ):
                break
        listed = [j for j in listed if j.title]
        if not listed:
            raise SoftBlocked(f"{board}: no postings in the answer")
        return listed
