"""Umantis, Varbi, Velora HR, We Recruit, CVWarehouse, HRlab and HR Manager,
each parsed from a small fixture shaped like the live response. The classes
are used directly (the registry is the lead's)."""

import json

import pytest

from jobmcp.vendors.base import BoardGone, SoftBlocked
from jobmcp.vendors.cvwarehouse import CVWarehouse
from jobmcp.vendors.hrlab import HRlab
from jobmcp.vendors.hrmanager import HRManager
from jobmcp.vendors.umantis import Umantis
from jobmcp.vendors.varbi import Varbi
from jobmcp.vendors.velorahr import VeloraHR
from jobmcp.vendors.werecruit import WeRecruit

from .test_vendors import FakeResp
from .test_vendors_more import html, routes

GUID = "a24ffcf5-b5fa-4bd8-87e6-f2f6b7d967c8"


@pytest.mark.parametrize(
    "vendor,url,expected",
    [
        (
            Umantis,
            "https://recruitingapp-5315.de.umantis.com/Jobs/All",
            "5315.de",
        ),
        (
            Umantis,
            "https://recruitingapp-2698.umantis.com/Vacancies/1/Description/2",
            "2698",
        ),
        (Umantis, "https://www.umantis.com/", None),
        (Umantis, "https://onlinehelp.umantis.com/x", None),
        (Varbi, "https://uu.varbi.com/what:job/jobID:1000365/", "uu"),
        (Varbi, "https://www.varbi.com/", None),
        (
            VeloraHR,
            "https://ocn.career.velorahr.com/ocn-285/offers/17158",
            "ocn-285",
        ),
        (VeloraHR, "https://ocn.career.velorahr.com/", None),
        (
            VeloraHR,
            "https://api.velorahr.com/api/public/career-site/285/offers",
            None,
        ),
        (
            WeRecruit,
            "https://careers.werecruit.io/en/idiap/offers/x-37b0ef",
            "idiap",
        ),
        (WeRecruit, "https://careers.werecruit.io/en-gb/we-show", "we-show"),
        (WeRecruit, "https://careers.werecruit.io/idiap", "idiap"),
        (WeRecruit, "https://careers.werecruit.io/en", None),
        (WeRecruit, "https://www.werecruit.io/en/idiap", None),
        (
            CVWarehouse,
            f"https://jobpage.cvwarehouse.com/?companyGuid={GUID.upper()}&lang=en-US",
            GUID,
        ),
        (
            CVWarehouse,
            f"https://jobpage.cvwarehouse.com/?companyguid={GUID}&job=1",
            GUID,
        ),
        (CVWarehouse, "https://jobpage.cvwarehouse.com/?job=1", None),
        (
            CVWarehouse,
            "https://www.cvwarehouse.com/?companyGuid=" + GUID,
            None,
        ),
        (
            HRlab,
            "https://app.hrlab.de/de/jobs/stadt_handel/7104",
            "stadt_handel",
        ),
        (HRlab, "https://app.hrlab.de/en/jobs/kern?raw_layout=true", "kern"),
        (HRlab, "https://app.hrlab.de/en/login", None),
        (HRlab, "https://www.hrlab.de/en/features/recruitment", None),
        (
            HRManager,
            "https://candidate.hr-manager.net/vacancies/list.aspx?customer=Skov",
            "skov",
        ),
        (
            HRManager,
            "https://api.hr-manager.net/JobPortal.svc/skov/PositionList/rss/",
            "skov",
        ),
        (HRManager, "https://candidate.hr-manager.net/Login.aspx", None),
        (HRManager, "https://api.hr-manager.net/Other.svc/skov/x", None),
    ],
)
def test_board_from_url(vendor, url, expected):
    assert vendor().board_from_url(url) == expected


def test_normalize_board():
    assert Umantis().normalize_board(" 5315.DE ") == "5315.de"
    assert VeloraHR().normalize_board("OCN-285") == "ocn-285"
    assert CVWarehouse().normalize_board(GUID.upper()) == GUID
    for vendor, bad in (
        (Umantis, "acme"),
        (VeloraHR, "ocn"),
        (CVWarehouse, "not-a-guid"),
    ):
        with pytest.raises(ValueError):
            vendor().normalize_board(bad)


# Umantis ---------------------------------------------------------------
def _umantis_page(items, nxt=""):
    rows = "".join(
        f'<li><h3><a href="/Vacancies/{i}/Description/2" target="_blank" '
        f'class="HSTableLinkSubTitle" aria-label="{t}" id="link_{i}">{t}'
        "</a></h3></li>"
        for i, t in items
    )
    pager = (
        f'<span data-pagination-next-href="{nxt}" data-pagination-from="1">'
        "</span>"
        if nxt
        else ""
    )
    return html(f"<html>{pager}<table>{rows}</table></html>")


def test_umantis_follows_the_next_link(monkeypatch):
    nxt = "?tc1152481=p2&amp;_search_token1152481=99#connectortable_1"
    routes(
        monkeypatch,
        [
            (
                "tc1152481=p2",
                _umantis_page(
                    [(4, "Fitter &amp; Turner"), (3, "Clerk")], nxt=nxt
                ),
            ),
            ("/Jobs/All", _umantis_page([(3, "Clerk"), (2, "Chef")], nxt=nxt)),
        ],
    )
    jobs = Umantis().fetch("5315.de")
    assert [j.title for j in jobs] == ["Clerk", "Chef", "Fitter & Turner"]
    assert jobs[0].url == (
        "https://recruitingapp-5315.de.umantis.com/Vacancies/3/Description/2"
    )


def test_umantis_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("/Jobs/All", _umantis_page([]))])
    assert Umantis().fetch("2698") == []
    r = html("<html>vendor site</html>")
    routes(monkeypatch, [("/Jobs/All", r)])
    r.url = "https://umantis.com/"  # a tenant that is gone lands here
    monkeypatch.setattr("jobmcp.http.get", lambda url, **kw: r)
    with pytest.raises(BoardGone):
        Umantis().fetch("2737")


# Varbi -----------------------------------------------------------------
RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Nya lediga jobb hos Uppsala universitet
</title><item><title>Doktorand</title>
<link>https://uu.varbi.com/en/what:job/jobID:1000365/</link>
<description>&lt;p&gt;Forskning &lt;b&gt;AI&lt;/b&gt;&lt;/p&gt;</description>
<pubDate>Fri, 11 Dec 2026 00:00:00 +0100</pubDate></item></channel></rss>"""


def test_varbi(monkeypatch):
    routes(monkeypatch, [("what:rssfeed", html(RSS))])
    [j] = Varbi().fetch("uu")
    assert j.title == "Doktorand" and j.company == "Uppsala universitet"
    assert j.url == "https://uu.varbi.com/en/what:job/jobID:1000365/"
    assert "Forskning" in j.description and "<" not in j.description


def test_varbi_empty_and_gone(monkeypatch):
    empty = '<rss version="2.0"><channel><title>t</title></channel></rss>'
    routes(monkeypatch, [("what:rssfeed", html(empty))])
    assert Varbi().fetch("uu") == []
    missing = html("<div>Error 404, Page not found.</div>")
    missing.status_code = 404
    routes(monkeypatch, [("what:rssfeed", missing)])
    with pytest.raises(BoardGone):
        Varbi().fetch("nosuchtenant")
    routes(monkeypatch, [("what:rssfeed", html("<p>oops</div>"))])
    with pytest.raises(BoardGone):  # not a feed
        Varbi().fetch("nosuchtenant")


# Velora HR -------------------------------------------------------------
def test_velorahr(monkeypatch):
    offer = {
        "title": "Desarrollador/a Senior",
        "description_html": "<p>Somos OCN</p>",
        "requirements_html": "<ul><li>Python</li></ul>",
        "city": "Almazora/Almassora",
        "province": "Castellón",
        "country": "ES",
        "work_mode": "presencial",
        "created_at": "2026-12-03T10:48:24+00:00",
        "offer_url": "https://ocn.career.velorahr.com/ocn-285/offers/17158",
    }
    routes(
        monkeypatch,
        [
            (
                "career-site/285/offers",
                FakeResp({"data": [offer], "success": True}),
            )
        ],
    )
    [j] = VeloraHR().fetch("ocn-285")
    assert j.location == "Almazora/Almassora, Castellón, ES"
    assert j.url.endswith("/ocn-285/offers/17158") and j.company == "ocn"
    assert "Somos OCN" in j.description and "Python" in j.description
    assert VeloraHR().public_url("ocn-285") == (
        "https://ocn.career.velorahr.com/ocn-285"
    )


def test_velorahr_empty(monkeypatch):
    routes(
        monkeypatch,
        [("career-site/1/offers", FakeResp({"data": [], "success": True}))],
    )
    assert VeloraHR().fetch("acme-1") == []


# We Recruit ------------------------------------------------------------
def _offer(slug, title):
    return {
        "Title": {"en-gb": title},
        "TitleTranslated": f"{title} F/M",
        "DefaultLanguage": "en-gb",
        "Company_Name": "IDIAP",
        "Address_City": "Martigny",
        "Address_State": "CH",
        "PublicationStartDate": "2026-11-15T22:18:15+00:00",
        "Url": f"https://careers.werecruit.io/en/idiap/offers/{slug}",
    }


def _werecruit_page(offers):
    return html(
        "<script>window.didomiConfig = {};\n"
        f"window.allOffers = {json.dumps(offers)};\n"
        "window.offersConfig = {};</script>"
    )


def test_werecruit_lists_then_reads_the_offer_page(monkeypatch):
    detail = (
        '<script type="application/ld&#x2B;json">'
        + json.dumps(
            {
                "@type": "JobPosting",
                "title": "Postdoc",
                "description": "<p>Research</p>",
                "hiringOrganization": {"name": "Audio Inference"},
            }
        )
        + "</script>"
    )
    routes(
        monkeypatch,
        [
            ("/offers/postdoc-37", html(detail)),
            (
                "/en/idiap",
                _werecruit_page([_offer("postdoc-37", "Postdoc")]),
            ),
        ],
    )
    [j] = WeRecruit().fetch("idiap")
    assert j.title == "Postdoc" and j.location == "Martigny, CH"
    assert j.company == "IDIAP" and j.description == "Research"


def test_werecruit_empty_and_failures(monkeypatch):
    routes(monkeypatch, [("/en/idiap", _werecruit_page([]))])
    assert WeRecruit().fetch("idiap") == []
    routes(monkeypatch, [("/en/idiap", html("<html>no list</html>"))])
    with pytest.raises(SoftBlocked):
        WeRecruit().fetch("idiap")
    routes(monkeypatch, [])  # 404
    with pytest.raises(BoardGone):
        WeRecruit().fetch("nosuchtenant")


# CVWarehouse -----------------------------------------------------------
def _block(jid, title, desc, loc=""):
    where = f'<div class="location"><i></i> {loc} </div>' if loc else ""
    return (
        f'<div data-jobdetail-job-id="{jid}" data-section="s" '
        'class="d-none"><div class="job-detail">'
        f'<h2 class="job-title"><strong>{title}</strong></h2>{where}'
        f'<div class="col-md-12 jobDescriptionText">{desc}</div>'
        "</div></div>"
    )


def test_cvwarehouse_front_page_and_sections(monkeypatch):
    sec = "76181137-3617-7c3d-0487-12f577dd8a64"
    front = (
        "<title>I-care Group Jobs</title>"
        f'<a href="/?companyGuid={GUID}&amp;lang=en-US&amp;section={sec}">'
        "x</a>"
    )
    section = (
        "<title>I-care Group Jobs</title>"
        + _block(11, "Engineer &amp; Co", "<p>Fix <b>machines</b></p>", "Geel")
        + _block(12, "Analyst", "<p>Analyse</p>")
    )
    routes(
        monkeypatch,
        [("section=" + sec, html(section)), ("companyGuid", html(front))],
    )
    jobs = CVWarehouse().fetch(GUID)
    assert [j.title for j in jobs] == ["Engineer & Co", "Analyst"]
    assert jobs[0].location == "Geel"
    assert jobs[0].url == (
        f"https://jobpage.cvwarehouse.com/?companyGuid={GUID}&job=11"
    )
    assert jobs[0].description == "Fix machines"


def test_cvwarehouse_jobs_on_the_front_page(monkeypatch):
    page = "<title>Waterleau Jobs</title>" + _block(5, "Leader", "<p>Lead</p>")
    routes(monkeypatch, [("companyGuid", html(page))])
    assert [j.title for j in CVWarehouse().fetch(GUID)] == ["Leader"]


def test_cvwarehouse_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("companyGuid", html("<title>X Jobs</title>"))])
    assert CVWarehouse().fetch(GUID) == []
    routes(
        monkeypatch,
        [("companyGuid", html("<title>Job Not Available</title>"))],
    )
    with pytest.raises(BoardGone):
        CVWarehouse().fetch(GUID)


# HRlab -----------------------------------------------------------------
OLD_LIST = """<title>Current Vacancies | KERN Group</title>
<div class="announcement__positions--list-category">Aachen</div><ul><li>
<a style="x" target="popup"
 href="/en/jobs/kern/12473?channel_id=&amp;raw_layout="
 onclick="window.open('/en/jobs/kern/12473?channel_id=&amp;raw_layout=')">
 Praktikum &amp; Projekt </a>
<span style="x"> Vollzeit - Aachen </span>
<a href="/en/jobs/kern/12473/apply">Apply</a></li></ul>"""
OLD_DETAIL = """<body><div class="announcement__details"><div
class="announcement__details--block"><p>Stellenbeschreibung</p><ul><li>Team
</li></ul></div></div></body>"""
NEW_LIST = """<title>Current vacancies | Stadt + Handel GmbH</title>
<h2>4 offene Stellen</h2><div class="flex"><a class="[ link ]"
 href="/de/jobs/stadt_handel/7104"><h3> Praktikant*in (m/w/d) </h3>
<span> Voll- oder Teilzeit - Dortmund </span></a>
<div><a class="[ button ]" href="/de/jobs/stadt_handel/7104">Zur
 Ausschreibung</a></div></div>"""


def test_hrlab_old_template_reads_the_announcement_block(monkeypatch):
    routes(
        monkeypatch,
        [
            ("/jobs/kern/12473", html(OLD_DETAIL)),
            ("/jobs/kern", html(OLD_LIST)),
        ],
    )
    [j] = HRlab().fetch("kern")
    assert j.title == "Praktikum & Projekt" and j.location == "Aachen"
    assert j.company == "KERN Group"
    assert j.url == "https://app.hrlab.de/en/jobs/kern/12473"
    assert "Stellenbeschreibung" in j.description and "Team" in j.description


def test_hrlab_new_template_reads_json_ld(monkeypatch):
    detail = ld_page = (
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@type": "JobPosting",
                "title": "Praktikant*in",
                "description": "<p>Aufgaben</p>",
                "datePosted": "2025-07-02",
            }
        )
        + "</script>"
    )
    assert ld_page
    routes(
        monkeypatch,
        [
            ("/jobs/stadt_handel/7104", html(detail)),
            ("/jobs/stadt_handel", html(NEW_LIST)),
        ],
    )
    [j] = HRlab().fetch("stadt_handel")  # the button link is not a 2nd job
    assert j.title == "Praktikant*in (m/w/d)"  # the list has the full title
    assert j.location == "Dortmund" and j.posted_at == "2025-07-02"
    assert j.description == "Aufgaben" and j.company == "Stadt + Handel GmbH"


def test_hrlab_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("/jobs/kern", html("<title>A | B</title>"))])
    assert HRlab().fetch("kern") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        HRlab().fetch("nosuchtenant")


# HR Manager ------------------------------------------------------------
HM_RSS = """<rss version="2.0" xmlns:a10="http://www.w3.org/2005/Atom">
<channel><title>HR Manager Talent Recruiter - Position List</title>
<item><guid isPermaLink="false">143930</guid>
<link>https://candidate.hr-manager.net/ApplicationInit.aspx?cid=1585&amp;ProjectId=143930&amp;DepartmentId=18959&amp;MediaId=5</link>
<a10:author/><title>Area Sales Manager, Japan</title>
<description>&lt;p&gt;SKOV &lt;b&gt;grows&lt;/b&gt;&lt;/p&gt;</description>
<pubDate>Mon, 24 Feb 2025 09:37:39 +0100</pubDate></item></channel></rss>"""


def test_hrmanager(monkeypatch):
    routes(monkeypatch, [("PositionList/rss", html(HM_RSS))])
    [j] = HRManager().fetch("skov")
    assert j.title == "Area Sales Manager, Japan"
    assert j.url.startswith("https://candidate.hr-manager.net/Application")
    assert j.description == "SKOV grows"


def test_hrmanager_empty_and_gone(monkeypatch):
    empty = '<rss version="2.0"><channel><title>t</title></channel></rss>'
    routes(monkeypatch, [("PositionList/rss", html(empty))])
    assert HRManager().fetch("kimdemo") == []
    bad = html(empty)
    bad.status_code = 400  # an alias that does not exist
    routes(monkeypatch, [("PositionList/rss", bad)])
    with pytest.raises(BoardGone):
        HRManager().fetch("nosuchalias")
