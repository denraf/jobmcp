"""The F batch of vendors (Taleez, Talentech, Talentsoft, Taleo, Taleo
Business Edition, Traffit), each parsed from a small fixture shaped like the
live response. The classes are used directly (not through the registry)."""

import json

import pytest

from jobmcp import http
from jobmcp.vendors.base import BoardGone, SoftBlocked
from jobmcp.vendors.taleez import Taleez
from jobmcp.vendors.talentech import Talentech
from jobmcp.vendors.talentsoft import Talentsoft
from jobmcp.vendors.taleo import Taleo, description_of
from jobmcp.vendors.taleotbe import TaleoBE
from jobmcp.vendors.traffit import Traffit

from .test_vendors import FakeResp
from .test_vendors_more import POSTING, html, routes


def status(code, content=b"", ctype="text/html"):
    r = FakeResp(content=content)
    r.status_code = code
    r.headers = {"content-type": ctype}
    return r


@pytest.mark.parametrize(
    "cls,url,expected",
    [
        (Taleez, "https://jobs.taleez.com/recrutements", "jobs"),
        (Taleez, "https://acme.taleez.com/api/careez", "acme"),
        (Taleez, "https://app.taleez.com/jobs", None),
        (Taleez, "https://taleez.com/apply/some-job-slug", None),
        (Talentech, "https://jobs.talentech.com/discreadis", "discreadis"),
        (
            Talentech,
            "https://jobs.talentech.com/standard/job/e9330d36d9594df3",
            "standard",
        ),
        (Talentech, "https://www.talentech.com/careers", None),
        (Talentech, "https://jobs.talentech.com/", None),
        (
            Talentsoft,
            "https://printemps-career.talent-soft.com/offre-de-emploi/x_1.aspx",
            "printemps-career",
        ),
        (Talentsoft, "https://www.talent-soft.com/fr", None),
        (
            Taleo,
            "https://hdr.taleo.net/careersection/ex/jobsearch.ftl",
            "hdr/ex",
        ),
        (
            Taleo,
            "https://uab.taleo.net/careersection/ext/jobdetail.ftl?job=T1",
            "uab/ext",
        ),
        (Taleo, "https://hdr.taleo.net/careersection/rest/jobboard/x", None),
        (Taleo, "https://phe.tbe.taleo.net/careersection/ex/a", None),
        (Taleo, "https://hdr.taleo.net/other/ex/jobsearch.ftl", None),
        (
            TaleoBE,
            "https://phe.tbe.taleo.net/phe02/ats/careers/v2/"
            "viewRequisition?org=CAMBRIDGEMA&cws=37&rid=1902",
            "phe02/CAMBRIDGEMA/37",
        ),
        (
            TaleoBE,
            "https://tre.tbe.taleo.net/tre01/ats/careers/v2/"
            "searchResults?org=Q8Z9AA&cws=37",
            "tre01/Q8Z9AA/37",
        ),
        (TaleoBE, "https://hdr.taleo.net/careersection/ex/x", None),
        (TaleoBE, "https://phe.tbe.taleo.net/phe02/ats/careers/v2/x", None),
        (
            TaleoBE,
            "https://phe.tbe.taleo.net/tre01/ats/careers/v2/s?org=A&cws=1",
            None,
        ),
        (
            Traffit,
            "https://sfsinternational.traffit.com/public/an/abc",
            "sfsinternational",
        ),
        (Traffit, "https://www.traffit.com/pl/", None),
    ],
)
def test_classify(cls, url, expected):
    got = cls().board_from_url(url)
    assert got == expected


def test_taleo_normalize():
    t = Taleo()
    assert t.normalize_board(" HDR/ex/ ") == "hdr/ex"
    with pytest.raises(ValueError):
        t.normalize_board("hdr")
    b = TaleoBE()
    assert b.normalize_board("PHE02/CAMBRIDGEMA/37") == "phe02/CAMBRIDGEMA/37"
    with pytest.raises(ValueError):
        b.normalize_board("phe02/CAMBRIDGEMA")
    z = Taleez()
    assert z.normalize_board("Jobs") == "jobs"


# Taleez ----------------------------------------------------------------
SITE = {
    "id": 1,
    "name": "Taleez",
    "slug": "jobs",
    "activated": True,
    "jobs": [
        {
            "id": 616318,
            "publishDate": 1796135108000,
            "label": "Business Developer SaaS H/F",
            "slug": "business-developer-saas-h-f-toulouse-taleez-cdi",
            "contract": "CDI",
            "location": {
                "city": "Toulouse",
                "region": "Occitanie",
                "country": "FR",
            },
            "remote": False,
        }
    ],
}


def test_taleez(monkeypatch):
    routes(
        monkeypatch,
        [
            ("/api/careez", FakeResp(SITE)),
            ("taleez.com/apply/", html(f"<html>{POSTING}</html>")),
        ],
    )
    [j] = Taleez().fetch("jobs")
    assert j.url == (
        "https://taleez.com/apply/business-developer-saas-h-f-toulouse-"
        "taleez-cdi"
    )
    assert j.location == "Berlin, DE"  # the posting page says it
    assert j.description.startswith("Build pipes")


def test_taleez_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("/api/careez", FakeResp({**SITE, "jobs": []}))])
    assert Taleez().fetch("jobs") == []
    routes(monkeypatch, [("/api/careez", status(401))])
    with pytest.raises(BoardGone):
        Taleez().fetch("nope")


# Talentech --------------------------------------------------------------
FEED_URL = (
    "https://careersites-api.talentech.io/feed/"
    "44b22af6-2b80-48c8-9b70-5c7eb48f7a03"
    "?domain_id=24468761-fcee-4dc2-b873-30928199e16a"
)
FEED = [
    {
        "job_id": "f4015f95",
        "location": "Stilling",
        "title": "Senior Software Developer",
        "apply_url": "https://candidate.hr-manager.net/ApplicationInit.aspx",
        "job_ad": "https://jobs.talentech.com/discreadis/job/f4015f95",
        "workplace_type": "",
    }
]


def test_talentech(monkeypatch):
    routes(
        monkeypatch,
        [
            ("careersites-api", FakeResp(FEED)),
            (
                "/discreadis/job/",
                html(
                    "<nav>Menu</nav><main><h1>Senior Software Developer</h1>"
                    "<p>Build things</p></main><footer>x</footer>"
                ),
            ),
            (
                "/discreadis",
                html(f'<html><script src="{FEED_URL}"></script></html>'),
            ),
        ],
    )
    [j] = Talentech().fetch("discreadis")
    assert j.url == "https://jobs.talentech.com/discreadis/job/f4015f95"
    assert j.location == "Stilling"
    assert "Build things" in j.description and "Menu" not in j.description


def test_talentech_gone(monkeypatch):
    routes(monkeypatch, [("jobs.talentech.com", html("<html>nope</html>"))])
    with pytest.raises(BoardGone):
        Talentech().fetch("nosuch")


# Talentsoft -------------------------------------------------------------
RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:a10="http://www.w3.org/2005/Atom" version="2.0"><channel>
<title>Export RSS des offres</title>
<item>
<link>https://acme-career.talent-soft.com/Pages/Offre/detailoffre.aspx?idOffre=672&amp;idOrigine=502&amp;LCID=1036</link>
<category>CDI</category><category>Carquefou</category>
<title>2026-672 - Vendeur conseil btob H/F</title>
<description>&lt;b&gt;Contrat : &lt;/b&gt;CDI&lt;br /&gt;
&lt;b&gt;Description du poste : &lt;/b&gt;&lt;br /&gt;
Rejoindre Acme</description>
<pubDate>Fri, 11 Dec 2026 08:57:45 Z</pubDate>
</item></channel></rss>"""

LIST = """<div class="ts-offer-card Layer"><h3 class="ts-offer-card__title">
<a class="ts-offer-card__title-link  "
 href="/offre-de-emploi/emploi-vendeur-conseil-btob-h-f_672.aspx"
 title="x">Vendeur conseil btob H/F</a></h3>
<div class="ts-offer-card-content offerContent">
<ul class="ts-offer-card-content__list ">
<li>R&#233;f. : 2026-672</li><li>11/12/2026</li>
<li class="noBorder">Loire Atlantique (44)</li></ul></div></div>
<div class="ts-offer-card Layer"><h3 class="ts-offer-card__title">
<a class="ts-offer-card__title-link  "
 href="/offre-de-emploi/emploi-technicien-h-f_653.aspx"
 title="y">Technicien H/F</a></h3>
<div class="ts-offer-card-content offerContent">
<ul class="ts-offer-card-content__list ">
<li>R&#233;f. : 2026-653</li><li>19/10/2026</li>
<li class="noBorder">Calvados (14)</li></ul></div></div>"""

DETAIL = (
    '<div class="ts-offer-details-content"><div><p>Missions: <b>vendre</b>'
    "</p></div></div><div>footer</div>"
)


def test_talentsoft(monkeypatch):
    pages = []

    def get(url, **kw):
        if "offerRss" in url:
            return FakeResp(content=RSS)
        if "liste-offres" in url:
            pages.append(kw["params"]["page"])
            # past the last page the list repeats its last page
            return html(LIST)
        return html(DETAIL)

    monkeypatch.setattr(http, "get", get)
    jobs = Talentsoft().fetch("acme-career")
    assert pages == [1, 2]
    assert [j.title for j in jobs] == [
        "Vendeur conseil btob H/F",
        "Technicien H/F",
    ]
    first, second = jobs
    assert first.description.startswith("Contrat")  # from the RSS
    assert first.url.endswith("idOffre=672&idOrigine=502&LCID=1036")
    assert second.url == (
        "https://acme-career.talent-soft.com/offre-de-emploi/"
        "emploi-technicien-h-f_653.aspx"
    )
    assert second.posted_at == "2026-10-19"
    assert second.location == "Calvados (14)"
    assert "vendre" in second.description  # from its own page


def test_talentsoft_blocked_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [("offerRss", FakeResp(content=b"Access denied for IP '1.2.3.4'"))],
    )
    with pytest.raises(SoftBlocked):
        Talentsoft().fetch("orange")
    routes(monkeypatch, [("offerRss", html("<!DOCTYPE html><html/>"))])
    with pytest.raises(BoardGone):
        Talentsoft().fetch("cnp")


def test_talentsoft_empty_feed(monkeypatch):
    empty = b'<?xml version="1.0"?><rss version="2.0"><channel/></rss>'
    routes(
        monkeypatch,
        [
            ("offerRss", FakeResp(content=empty)),
            ("liste-offres", html("<html>0 offre(s)</html>")),
        ],
    )
    assert Talentsoft().fetch("quiet") == []


# Taleo Enterprise -------------------------------------------------------
SEARCH_PAGE = "<script>var o = { portalNo: '101430233' };</script>"
REQS = {
    "requisitionList": [
        {
            "jobId": "795217",
            "contestNo": "198625",
            "column": [
                "EVSE Design Manager",
                '["United States-California-Los Angeles"]',
                "Dec 12, 2026",
            ],
            "locationsColumns": [1],
        },
        {
            "jobId": "795260",
            "contestNo": "198626",
            "column": [
                "Project Delivery Leader",
                '["Multiple Locations"]',
                "Dec 11, 2026",
            ],
            "locationsColumns": [1],
        },
    ],
    "pagingData": {"currentPageNo": 1, "pageSize": 25, "totalCount": 2},
}
TALEO_DETAIL = (
    '<html><input value="x"/>rdPager!|!true!|!'
    "!*!%3Cp%3EAt HDR we%3Cb%3E build%3C/b%3E%3C/p%3E!|!false!|!"
    "!*!%3Cul%3E%3Cli%3EDegree%3C/li%3E%3C/ul%3E!|!"
    "</html>"
)


def test_taleo_description_payload():
    assert description_of(TALEO_DETAIL) == "At HDR we build\n\n- Degree"


def test_taleo(monkeypatch):
    sent = []

    def post(url, **kw):
        sent.append((url, kw))
        return FakeResp(REQS)

    routes(
        monkeypatch,
        [
            ("jobsearch.ftl", html(SEARCH_PAGE)),
            ("jobdetail.ftl", html(TALEO_DETAIL)),
        ],
    )
    monkeypatch.setattr(http, "post", post)
    jobs = Taleo().fetch("hdr/ex")
    assert len(sent) == 1  # 2 of 2 on the first page: no second request
    assert sent[0][1]["params"]["portal"] == "101430233"
    assert sent[0][1]["json"]["pageNo"] == 1
    first = jobs[0]
    assert first.url == (
        "https://hdr.taleo.net/careersection/ex/jobdetail.ftl"
        "?job=198625&lang=en"
    )
    assert first.location == "United States-California-Los Angeles"
    assert first.posted_at == "2026-12-12"
    assert first.description.startswith("At HDR we")


def test_taleo_empty_and_gone(monkeypatch):
    empty = {"requisitionList": [], "pagingData": {"totalCount": 0}}
    routes(monkeypatch, [("jobsearch.ftl", html(SEARCH_PAGE))])
    monkeypatch.setattr(http, "post", lambda *a, **k: FakeResp(empty))
    assert Taleo().fetch("hdr/ex") == []
    routes(monkeypatch, [("jobsearch.ftl", html("<html>Error</html>"))])
    with pytest.raises(BoardGone):
        Taleo().fetch("hdr/nosuch")


# Taleo Business Edition -------------------------------------------------
def tbe_card(rid, title, where):
    href = (
        "https://phe.tbe.taleo.net/phe02/ats/careers/v2/viewRequisition"
        f"?org=CAMBRIDGEMA&amp;cws=37&amp;rid={rid}"
    )
    return f"""<div class="oracletaleocwsv2-accordion-block">
<div class="oracletaleocwsv2-accordion-head-info">
<h4 class="oracletaleocwsv2-head-title"><a href="{href}"
 class="viewJobLink">{title}</a></h4>
<div tabindex="0" >Open Until Filled</div>
<div tabindex="0" >Auditing</div>
<div tabindex="0" >{where}</div>
</div><!--/.accordion-head-info -->
</div>"""


def test_taleotbe(monkeypatch):
    seen = []

    def get(url, **kw):
        seen.append(kw.get("params"))
        if "viewRequisition" in url:
            return html(f"<html>{POSTING}</html>")
        params = kw.get("params") or {}
        if "next" in params:  # the second page: a short one
            return html(
                '<div class="oracletaleocwsv2-x"></div>'
                + tbe_card(1903, "Auditor", "Boston")
            )
        cards = "".join(
            tbe_card(i, f"Job {i}", "None") for i in range(1890, 1900)
        )
        return html('<div class="oracletaleocwsv2-x"></div>' + cards)

    monkeypatch.setattr(http, "get", get)
    jobs = TaleoBE().fetch("phe02/CAMBRIDGEMA/37")
    assert len(jobs) == 11
    assert {"next": "", "rowFrom": 10} in seen
    assert jobs[0].url.endswith(
        "viewRequisition?org=CAMBRIDGEMA&cws=37&rid=1890"
    )
    assert jobs[0].location == "Berlin, DE"  # from the posting's JSON-LD
    assert jobs[-1].url.endswith("rid=1903")


def test_taleotbe_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [("searchResults", html('<div class="oracletaleocwsv2-x"></div>'))],
    )
    assert TaleoBE().fetch("phe02/EMPTYORG/37") == []
    routes(monkeypatch, [("searchResults", html("<html>login</html>"))])
    with pytest.raises(BoardGone):
        TaleoBE().fetch("phe02/NOSUCH/37")


# Traffit ----------------------------------------------------------------
TRAFFIT = {
    "count": 2,
    "items": [
        {
            "title": "Magazyn kurierski",
            "url": "https://acme.traffit.com/public/an/aaa?source=career_page",
            "validStart": 1793031235,
            "description": "<p>Praca w <b>magazynie</b></p>",
            "requirements": "<ul><li>Sumiennosc</li></ul>",
            "locations": [
                {
                    "locality": "Marki",
                    "region1": "Mazowieckie",
                    "country": "PL",
                }
            ],
        },
        {
            "name": "Kierowca",
            "url": "https://acme.traffit.com/public/an/bbb?source=career_page",
            "geolocation": json.dumps(
                {"locality": "Genk", "country": "Belgium"}
            ),
        },
    ],
}


def test_traffit(monkeypatch):
    calls = []

    def get(url, **kw):
        calls.append(kw["params"])
        return FakeResp(TRAFFIT)

    monkeypatch.setattr(http, "get", get)
    a, b = Traffit().fetch("acme")
    assert len(calls) == 1 and calls[0]["limit"] == 100
    assert a.title == "Magazyn kurierski"
    assert a.location == "Marki, Mazowieckie, PL"
    assert a.posted_at == "2026-10-26"
    assert "magazynie" in a.description and "Sumiennosc" in a.description
    assert b.title == "Kierowca" and b.location == "Genk, Belgium"


def test_traffit_empty_and_gone(monkeypatch):
    routes(
        monkeypatch, [("public/an/list", FakeResp({"count": 0, "items": []}))]
    )
    assert Traffit().fetch("traffit") == []
    routes(monkeypatch, [("public/an/list", status(503))])
    with pytest.raises(BoardGone):
        Traffit().fetch("nosuch")
    routes(monkeypatch, [("public/an/list", status(200))])
    # 200 with an HTML body (not JSON) is an unknown tenant too
    r = status(200)
    r.json = lambda: (_ for _ in ()).throw(ValueError("html"))
    routes(monkeypatch, [("public/an/list", r)])
    with pytest.raises(BoardGone):
        Traffit().fetch("eobuwie")
