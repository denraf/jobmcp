"""AppOne, ApplicantStack, Avature, BeeSite, ClearCompany and Collage HR,
parsed from small fixtures shaped like the live responses. The classes are
used directly (not through the registry)."""

import json

import pytest

from jobmcp.vendors.appone import AppOne
from jobmcp.vendors.applicantstack import ApplicantStack
from jobmcp.vendors.avature import Avature
from jobmcp.vendors.base import BoardGone
from jobmcp.vendors.beesite import BeeSite
from jobmcp.vendors.clearcompany import ClearCompany
from jobmcp.vendors.collage import Collage

from .test_vendors import FakeResp
from .test_vendors_more import html, ld, routes


def gone(resp=None):
    r = resp or FakeResp(content=b"nope")
    r.status_code = 404
    return r


@pytest.mark.parametrize(
    "vendor,url,expected",
    [
        (
            AppOne,
            "https://jobs.appone.com/prairieengineers",
            "prairieengineers",
        ),
        (
            AppOne,
            "https://jobs.appone.com/api/portal/v1/companyjobposts/Acme",
            "acme",
        ),
        (AppOne, "https://jobs.appone.com/api/other", None),
        (AppOne, "https://jobs.appone.com/", None),
        (AppOne, "https://apply.appone.com/job/6b106b56ee", None),
        (
            ApplicantStack,
            "https://tapclicks.applicantstack.com/x/openings",
            "tapclicks",
        ),
        (
            ApplicantStack,
            "https://TapClicks.applicantstack.com/x/detail/a2k09fb3j1md",
            "tapclicks",
        ),
        (ApplicantStack, "https://www.applicantstack.com/pricing", None),
        (ApplicantStack, "https://public.applicantstack.com/x.png", None),
        (
            Avature,
            "https://bloomberg.avature.net/careers/SearchJobs?jobOffset=12",
            "bloomberg/careers",
        ),
        (
            Avature,
            "https://careers.avature.net/en_US/main/JobDetail/x/7055",
            "careers/en_US/main",
        ),
        (Avature, "https://www.avature.net/", None),
        (Avature, "https://bloomberg.avature.net/", None),
        (
            BeeSite,
            "https://porsche-beesite-production-gjb.app.beesite.de/search",
            "porsche-beesite-production-gjb",
        ),
        (BeeSite, "https://app.beesite.de/", None),
        (BeeSite, "https://www.beesite.de/en/", None),
        (
            ClearCompany,
            "https://apply.clearcompany.com/ShareOurStrength",
            "shareourstrength",
        ),
        (
            ClearCompany,
            "https://etcconnect.clearcompany.com/careers/jobs/1/apply",
            "etcconnect",
        ),
        (ClearCompany, "https://etcconnect.clearcompany.com/blog", None),
        (ClearCompany, "https://careers-api.clearcompany.com/careers/x", None),
        (ClearCompany, "https://www.clearcompany.com/careers", None),
        (Collage, "https://secure.collage.co/jobs/collage/67086", "collage"),
        (Collage, "https://secure.collage.co/login", None),
        (Collage, "https://api.collage.co/v1/positions/collage", None),
    ],
)
def test_board_from_url(vendor, url, expected):
    assert vendor().board_from_url(url) == expected


def test_avature_board_names():
    v = Avature()
    assert v.normalize_board("Bloomberg/careers/") == "bloomberg/careers"
    assert v.normalize_board("careers/en_US/main") == "careers/en_US/main"
    with pytest.raises(ValueError):
        v.normalize_board("bloomberg")


APPONE = {
    "companyName": "Prairie Engineers",
    "jobPosts": [
        {
            "jobPostUrl": "https://apply.appone.com/job/6b0b7e5f",
            "jobPostId": "6b0b7e5f",
            "jobTitle": " Senior Surveyor ",
            "jobType": "Full Time",
            "location": "Columbia, IL",
            "datePosted": "2026-11-29T01:53:16Z",
            "workplaceType": "REMOTE",
        },
        {"jobPostId": "abc123", "jobTitle": "Technician", "location": ""},
        {"jobTitle": "No link"},
    ],
}


def test_appone(monkeypatch):
    routes(monkeypatch, [("companyjobposts/prairie", FakeResp(APPONE))])
    a, b = AppOne().fetch("prairie")
    assert a.title == "Senior Surveyor" and a.company == "Prairie Engineers"
    assert a.location == "Remote Columbia, IL" and a.posted_at.startswith(
        "2026"
    )
    assert b.url == "https://apply.appone.com/job/abc123"


def test_appone_empty_and_gone(monkeypatch):
    routes(
        monkeypatch, [("/ok", FakeResp({"companyName": "X", "jobPosts": []}))]
    )
    assert AppOne().fetch("ok") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        AppOne().fetch("nope")


def openings(rows, total=None):
    body = "".join(
        f'<tr class="oddrow"><td class=""><a href="https://Acme.applicantstack'
        f'.com/x/detail/{i}?pge=1">{t}</a></td><td class="">Sales</td>'
        f'<td class="">{loc}</td></tr>'
        for i, t, loc in rows
    )
    return html(
        '<div id="contenttitle">Job Openings</div>'
        '<table id="data-table" class="displaytable"><thead><tr>'
        '<th onclick="dosort(0)">Title</th>'
        '<th onclick="dosort(1)">Department&nbsp;&#x25B4;</th>'
        '<th onclick="dosort(2)">Location</th></tr></thead>'
        f"<tbody>{body}</tbody></table>"
        f'<div class="tablepager">Showing 1 - {len(rows)}</div>'
    )


def test_applicantstack(monkeypatch):
    pages = {
        "pge=1": openings([("a1", "Account Executive", "San Jose, CA")]),
        "pge=2": html("<p>no table here</p>"),
    }
    detail = html(
        ld(
            title="Account Executive",
            description="<p>We are hiring</p>",
            datePosted="2026-11-16",
            jobLocation={
                "@type": "Place",
                "address": {"addressLocality": "San Jose"},
            },
        )
    )
    routes(
        monkeypatch,
        [
            ("openings?pge=1", pages["pge=1"]),
            ("openings?pge=2", pages["pge=2"]),
            ("/x/detail/a1", detail),
        ],
    )
    [j] = ApplicantStack().fetch("acme")
    assert j.url == "https://acme.applicantstack.com/x/detail/a1"
    assert j.title == "Account Executive" and j.location == "San Jose"
    assert j.description == "We are hiring" and j.posted_at == "2026-11-16"


def test_applicantstack_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("openings", html("<p>No openings</p>"))])
    assert ApplicantStack().fetch("acme") == []
    # a closed tenant redirects to a "not found" page elsewhere
    moved = html("<p>x</p>")
    monkeypatch.setattr(
        "jobmcp.vendors.applicantstack.http.get",
        lambda url, **kw: _moved(moved),
    )
    with pytest.raises(BoardGone):
        ApplicantStack().fetch("acme")


def _moved(resp):
    resp.url = "https://acme.applicantstack.com/x/not_found/jobboard"
    return resp


def avature_page(rows, nxt=""):
    arts = "".join(
        f'<article class="article article--result"><div><h3 class="t">'
        f'<a class="link" href="{u}">\n {t} \n</a></h3>'
        f'<span class="list-item-location">{loc}</span></div></article>'
        for u, t, loc in rows
    )
    link = (
        f'<a class="x paginationNextLink" href="{nxt}" aria-label="n">N</a>'
        if nxt
        else ""
    )
    return html(f"<html><body>{arts}{link}</body></html>")


def test_avature_pages_and_detail(monkeypatch):
    base = "https://acme.avature.net/careers"
    p1 = avature_page(
        [(f"{base}/JobDetail/Eng/1", "Engineer", "Berlin, Germany")],
        nxt=f"{base}/SearchJobs/?jobRecordsPerPage=1&amp;jobOffset=1",
    )
    p2 = avature_page([(f"{base}/JobDetail/Ops/2", "Ops &amp; Co", "")])
    long = "Responsibilities include building and running the platform."
    detail = html(
        '<div class="article__content__view__field__value">Engineer</div>'
        '<div class="article__content__view__field__value">'
        f"<div><p>{long}</p></div></div>"
    )
    routes(
        monkeypatch,
        [
            ("jobOffset=1", p2),
            ("SearchJobs", p1),
            ("/JobDetail/", detail),
        ],
    )
    a, b = Avature().fetch("acme/careers")
    assert (a.title, a.location) == ("Engineer", "Berlin, Germany")
    assert a.url == f"{base}/JobDetail/Eng/1" and long in a.description
    assert b.title == "Ops & Co"


def test_avature_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("SearchJobs", avature_page([]))])
    assert Avature().fetch("acme/careers") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        Avature().fetch("acme/careers")


def bee(items, total):
    return FakeResp(
        {
            "SearchResult": {
                "SearchResultCountAll": total,
                "SearchResultItems": [
                    {"MatchedObjectId": i, "MatchedObjectDescriptor": d}
                    for i, d in items
                ],
            }
        }
    )


def test_beesite_body_in_search_and_from_page(monkeypatch):
    loc = [{"CityName": "Stuttgart", "CountryName": "Germany"}]
    with_body = {
        "PositionTitle": "Werkstudent",
        "PositionURI": "https://jobs.example.com/a-1",
        "PublicationStartDate": "2026-12-03",
        "ParentOrganizationName": "Example AG",
        "PositionLocation": loc,
        "PositionFormattedDescription": [
            {"Tasks": "<p>Do things</p>", "Qualifications": "<p>Know it</p>"}
        ],
    }
    no_body = {
        "PositionTitle": "Consultant",
        "PositionURI": "https://jobs.example.com/index.php?ac=jobad&id=2",
        "PositionLocation": loc,
    }
    # the page carries a stray word before the JSON-LD and escaped HTML
    page = html(
        '<script type="application/ld+json">entryLevel\n'
        + json.dumps(
            [
                {
                    "@type": "JobPosting",
                    "title": "Consultant",
                    "datePosted": "2025-09-09",
                    "description": "&lt;h2&gt;Aufgaben&lt;/h2&gt;&lt;p&gt;"
                    "Beratung&lt;/p&gt;",
                }
            ]
        )
        + "</script>"
    )
    routes(
        monkeypatch,
        [
            (
                "app.beesite.de/search",
                bee([("1", with_body), ("2", no_body)], 2),
            ),
            ("ac=jobad&id=2", page),
        ],
    )
    a, b = BeeSite().fetch("example")
    assert a.company == "Example AG" and a.location == "Stuttgart, Germany"
    assert a.description == "Do things\n\nKnow it"
    assert b.url.endswith("id=2") and "Beratung" in b.description
    assert "<" not in b.description and b.posted_at == "2025-09-09"


def test_beesite_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("search", bee([], 0))])
    assert BeeSite().fetch("example") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        BeeSite().fetch("example")


SITE_PAGE = (
    '<div id="careers" data-site-id="482263ae-a73c-1896-73ed-10fe89ed50c9">'
)


def cc_result(i, title, **kw):
    return {
        "id": i,
        "positionTitle": title,
        "description": "<p>About the role</p>",
        "applyLink": f"https://acme.clearcompany.com/careers/jobs/{i}/apply",
        "locations": [
            {"city": "Washington", "subdivision": "DC", "country": "US"}
        ],
        **kw,
    }


def test_clearcompany(monkeypatch):
    api = FakeResp(
        {
            "results": [
                cc_result("j1", "Analyst", location="Washington DC"),
                cc_result("j2", "Manager"),
            ],
            "currentPageIndex": 0,
            "totalCount": 2,
        }
    )
    routes(
        monkeypatch,
        [
            ("careers-api.clearcompany.com/v1/482263ae", api),
            ("apply.clearcompany.com/acme", html(SITE_PAGE)),
        ],
    )
    a, b = ClearCompany().fetch("acme")
    assert a.url == "https://acme.clearcompany.com/careers/jobs/j1"
    assert a.location == "Washington DC" and b.location == "Washington, DC, US"
    assert a.description == "About the role"


def test_clearcompany_empty_and_gone(monkeypatch):
    empty = FakeResp({"results": [], "totalCount": 0})
    routes(
        monkeypatch,
        [
            ("careers-api", empty),
            ("apply.clearcompany.com/acme", html(SITE_PAGE)),
        ],
    )
    assert ClearCompany().fetch("acme") == []
    # no site id in the page: the slug is not a careers site
    routes(monkeypatch, [("apply.clearcompany.com/acme", html("<p>x</p>"))])
    with pytest.raises(BoardGone):
        ClearCompany().fetch("acme")


def test_collage(monkeypatch):
    data = {
        "positions": [
            {
                "id": 67086,
                "title": "Payroll Coordinator",
                "location": "Canada (Remote)",
                "description": "<h1>Collage</h1><p>Join us</p>",
                "createdDate": "2026-11-13T20:32:13Z",
                "hostedUrl": "https://secure.collage.co/jobs/collage/67086",
            },
            {"id": 1, "title": "No url"},
        ]
    }
    routes(monkeypatch, [("positions/collage", FakeResp(data))])
    [j] = Collage().fetch("collage")
    assert j.title == "Payroll Coordinator" and j.location == "Canada (Remote)"
    assert j.url.endswith("/collage/67086") and "Join us" in j.description


def test_collage_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("positions/x", FakeResp({"positions": []}))])
    assert Collage().fetch("x") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        Collage().fetch("x")
