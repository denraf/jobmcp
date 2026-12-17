"""Vendors E (Polymer, PrevueAPS, Prospective, ReachMee, Recman, Red Rover
K12, SchoolSpring): each parsed from a small fixture shaped like the live
response. Classes are used directly, not through the registry."""

import pytest

from jobmcp.models import Job
from jobmcp.vendors.base import BoardGone
from jobmcp.vendors.polymer import Polymer
from jobmcp.vendors.prevueaps import PrevueAPS
from jobmcp.vendors.prospective import Prospective
from jobmcp.vendors.reachmee import ReachMee
from jobmcp.vendors.recman import Recman
from jobmcp.vendors.redrover import RedRover
from jobmcp.vendors.schoolspring import SchoolSpring

from .test_vendors import FakeResp
from .test_vendors_more import html, ld, routes

VALIDATOR = "a88010a77db86763b030e23bda1bd2ba"


@pytest.mark.parametrize(
    "vendor,url,expected",
    [
        (Polymer(), "https://jobs.polymer.co/eli/41538", "eli"),
        (Polymer(), "https://jobs.polymer.co/Themis", "themis"),
        (Polymer(), "https://jobs.polymer.co/", None),
        (Polymer(), "https://polymer.co/eli", None),
        (
            PrevueAPS(),
            "https://medicinehat.prevueaps.ca/jobs/1",
            "medicinehat",
        ),
        (PrevueAPS(), "https://www.prevueaps.ca/", None),
        (PrevueAPS(), "https://a.b.prevueaps.ca/jobs/", None),
        (
            Prospective(),
            "https://ringier.prospective.ch/index.cfm?sprCd=en&seq=13",
            "ringier",
        ),
        (Prospective(), "https://www.prospective.ch/", None),
        (Prospective(), "https://prospective.ch/unternehmen/", None),
        (
            ReachMee(),
            "https://web103.reachmee.com/ext/I003/304/main?site=2"
            f"&lang=EN&validator={VALIDATOR}",
            f"web103/I003/304/2/{VALIDATOR}",
        ),
        (
            ReachMee(),
            "https://web103.reachmee.com/ext/I003/304/job?site=2"
            f"&validator={VALIDATOR.upper()}&job_id=15264",
            f"web103/I003/304/2/{VALIDATOR}",
        ),
        (ReachMee(), "https://web103.reachmee.com/ext/I003/304/main", None),
        (
            ReachMee(),
            "https://www.reachmee.com/ext/I003/304/main?site=2",
            None,
        ),
        (Recman(), "https://sfoxmodel.recman.page/job/494213", "sfoxmodel"),
        (Recman(), "https://www.recman.page/jobs", None),
        (Recman(), "https://sfoxmodel.recman.io/jobs", None),
        (RedRover(), "https://jobs.redroverk12.com/org/cvsd", "cvsd"),
        (
            RedRover(),
            "https://jobs.redroverk12.com/org/1287/opening/218080?x=1",
            "1287",
        ),
        (RedRover(), "https://jobs.redroverk12.com/", None),
        (RedRover(), "https://jobs.redroverk12.com/_next/x.js", None),
        (RedRover(), "https://www.redroverk12.com/org/cvsd", None),
        (
            SchoolSpring(),
            "https://scottsdale.schoolspring.com/?jobid=1",
            "scottsdale",
        ),
        (SchoolSpring(), "https://www.schoolspring.com/jobs", None),
        (SchoolSpring(), "https://api.schoolspring.com/api/Jobs", None),
    ],
)
def test_classify(vendor, url, expected):
    assert vendor.board_from_url(url) == expected


def test_reachmee_normalize_board():
    v = ReachMee()
    board = f"web103/I003/304/2/{VALIDATOR}"
    assert v.normalize_board(board) == board
    assert v.normalize_board(f"web103/i003/304/2/{VALIDATOR.upper()}") == board
    url = f"web103.reachmee.com/ext/I003/304/main?site=2&validator={VALIDATOR}"
    assert v.normalize_board(url) == board
    with pytest.raises(ValueError):
        v.normalize_board("chalmers")
    assert v.public_url(board).endswith(f"main?site=2&validator={VALIDATOR}")


# Polymer ----------------------------------------------------------------


def _polymer_item(i, **kw):
    return {
        "id": i,
        "job_id": i,
        "title": "Staff Engineer",
        "city": "New York City",
        "state_region": "NY",
        "organization_name": "Eli",
        "published_at": "2026-10-12T20:21:11.149Z",
        "display_location": "New York City, NY",
        "job_post_url": f"https://jobs.polymer.co/eli/{i}",
        "remoteness_pretty": "Hybrid",
        **kw,
    }


def test_polymer(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "/jobs/41538",
                FakeResp(
                    {
                        "id": "41538",
                        "description": "<h2>About Eli</h2><p>Build</p>",
                        "display_location": "New York City, NY",
                        "published_at": "2026-10-12T20:21:11.149Z",
                    }
                ),
            ),
            (
                "/jobs",
                FakeResp(
                    {
                        "items": [
                            _polymer_item(41538),
                            _polymer_item(
                                41539,
                                remoteness_pretty="Remote",
                                display_location="Austin, TX",
                            ),
                        ],
                        "meta": {"page": 1, "is_last": True},
                    }
                ),
            ),
        ],
    )
    jobs = Polymer().fetch("eli")
    assert [j.url for j in jobs] == [
        "https://jobs.polymer.co/eli/41538",
        "https://jobs.polymer.co/eli/41539",
    ]
    assert jobs[0].company == "Eli" and jobs[0].location == "New York City, NY"
    assert jobs[0].description.startswith("About Eli")
    assert jobs[1].location == "Remote Austin, TX"


def test_polymer_pages_until_last(monkeypatch):
    seen = []

    def get(url, **kw):
        page = kw["params"]["page"]
        seen.append(page)
        items = [_polymer_item(page)]
        return FakeResp(
            {"items": items, "meta": {"page": page, "is_last": page == 2}}
        )

    monkeypatch.setattr("jobmcp.http.get", get)
    jobs = Polymer().fetch(
        "eli",
        {
            j: Job("polymer", "eli", "t", "c", "", j, "", "x")
            for j in (
                "https://jobs.polymer.co/eli/1",
                "https://jobs.polymer.co/eli/2",
            )
        },
    )
    assert seen == [1, 2] and len(jobs) == 2


def test_polymer_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [("/jobs", FakeResp({"items": [], "meta": {"is_last": True}}))],
    )
    assert Polymer().fetch("eli") == []
    gone = FakeResp({"errors": {"general": ["no careers_page found"]}})
    gone.status_code = 422
    routes(monkeypatch, [("/jobs", gone)])
    with pytest.raises(BoardGone):
        Polymer().fetch("nope")


# PrevueAPS --------------------------------------------------------------

PREVUE_PAGE = (
    '<script>mountingData.courierCurrentRouteData = {"domain_id":"918",'
    '"career_site_name":"City of Medicine Hat"};</script>'
)


def test_prevueaps(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "/core/jobs/918",
                FakeResp(
                    {
                        "success": True,
                        "data": {
                            "jobs": [
                                {
                                    "id": 32014,
                                    "title": "911 Communications Operator ",
                                    "orgTitle": "FES-Communications Centre",
                                    "startDateRef": "Nov 20, 2026",
                                    "jobLocation": "Medicine Hat, AB, Canada",
                                    "workplaceType": "Onsite",
                                    "jobUrl": "https://medicinehat.prevueaps.ca/jobs/32014",
                                }
                            ]
                        },
                    }
                ),
            ),
            (
                "/jobs/32014",
                html(
                    "<html>"
                    + ld(
                        title="911 Communications Operator",
                        description="<p>Answer calls</p>",
                    )
                    + "</html>"
                ),
            ),
            ("/jobs/", html(PREVUE_PAGE)),
        ],
    )
    [j] = PrevueAPS().fetch("medicinehat")
    assert j.vendor == "prevueaps" and j.title == "911 Communications Operator"
    assert j.location == "Medicine Hat, AB, Canada"
    assert j.url == "https://medicinehat.prevueaps.ca/jobs/32014"
    assert j.description == "Answer calls"


def test_prevueaps_gone_and_empty(monkeypatch):
    page = html("<html>Not set</html>")
    page.url = "https://x.prevueaps.ca/notset.php?x&root=30"

    def get(url, **kw):
        return page

    monkeypatch.setattr("jobmcp.http.get", get)
    with pytest.raises(BoardGone):
        PrevueAPS().fetch("x")
    routes(
        monkeypatch,
        [
            (
                "/core/jobs/918",
                FakeResp({"success": True, "data": {"jobs": []}}),
            ),
            ("/jobs/", html(PREVUE_PAGE)),
        ],
    )
    assert PrevueAPS().fetch("medicinehat") == []


# Prospective ------------------------------------------------------------


def _item(url, title, place):
    return f"""<div class="platform-item">
<div class="section group change"><div class="col span_1_of_1">
<div class="itemlist_jobtitle">
<a href="{url}" onclick="window.open(this.href);return false;">{title}</a>
</div></div></div>
<div class="section group">
<div class="col span_3_of_4"><div class="itemlist_label">Arbeitsort</div>
<div class="itemlist_arbeitsort">{place}</div></div>
</div></div>"""


def _pager(nxt=None):
    more = (
        f"<td><a href='{nxt}' class='backfor-more' title='next'>x</a></td>"
        if nxt
        else "<td><span class='backfor-more-no'>&nbsp;</span></td>"
    )
    return (
        "<div class=\"platform-backfor bottom\"><div class='backfor-frame'>"
        f"<table>{more}</table></div></div>"
    )


def test_prospective_pages(monkeypatch):
    p1 = (
        '<html><title>Career</title><div id="itemlist">'
        + _item(
            "https://jobs.acme.ch/offene-stellen/A/1",
            "Retention Manager",
            "Zürich",
        )
        + _item(
            "https://jobs.acme.ch/offene-stellen/B/2",
            "Cook &amp; Chef",
            "Bern",
        )
        + "</div>"
        + _pager("/index.cfm?sprCd=en&amp;wlgo=1&amp;seq=3")
        + "</html>"
    )
    p2 = (
        '<html><div id="itemlist">'
        + _item("https://jobs.acme.ch/offene-stellen/C/3", "Nurse", "Basel")
        + "</div>"
        + _pager()
        + "</html>"
    )
    routes(monkeypatch, [("seq=3", html(p2)), ("index.cfm", html(p1))])
    jobs = Prospective().fetch("acme")
    assert [j.title for j in jobs] == [
        "Retention Manager",
        "Cook & Chef",
        "Nurse",
    ]
    assert jobs[0].location == "Zürich"
    assert jobs[0].url == "https://jobs.acme.ch/offene-stellen/A/1"


def test_prospective_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "index.cfm",
                html("<html><title>Career</title>" + _pager() + "</html>"),
            )
        ],
    )
    assert Prospective().fetch("axa") == []
    routes(
        monkeypatch,
        [("index.cfm", html("<html><title>Fehlermeldung</title></html>"))],
    )
    with pytest.raises(BoardGone):
        Prospective().fetch("nope")


# ReachMee ---------------------------------------------------------------

BOARD = f"web103/I003/304/2/{VALIDATOR}"
_RM = "https://web103.reachmee.com/ext/I003/304/job?site=2&lang=UK"
_RM += f"&validator={VALIDATOR}"
REACHMEE_LIST = f"""<html><title>Chalmers | Vacancies</title>
<table id='jobsTable'><thead><tr><th id='col-2'>Commission id <i></i></th>
<th id='col-1'>Job ad header</th><th id='col-6'>Application deadline</th>
<th id='col-9'>Location</th></tr></thead>
<tbody>
<tr>
<td>20260612</td>
<td><a href='{_RM}&job_id=15264' class='btn btn-link'>Objektledare</a>
</td>
<td><span>Application deadline:</span> 28/12/2026</td>
<td>G\u00f6teborg</td>
</tr><tr>
<td>20260578</td>
<td><a href='{_RM}&job_id=15228' class='btn btn-link'>Postdoc</a>
</td>
<td>31/01/2027</td>
<td></td>
</tr></tbody></table></html>"""
REACHMEE_JOB = """<main><h1 id="jobad-heading">Objektledare</h1>
<div class="jobad-body">
<p class="prefix-text"></p>
<p>Join us.</p><ul><li>Lead</li></ul>
<p class="suffix-text"></p>
</div><nav>Back</nav></main>"""


def test_reachmee(monkeypatch):
    routes(
        monkeypatch,
        [
            ("job_id=15264", html(REACHMEE_JOB)),
            ("job_id=15228", html("<main>nothing</main>")),
            ("/main?", html(REACHMEE_LIST)),
        ],
    )
    jobs = ReachMee().fetch(BOARD)
    assert [j.title for j in jobs] == ["Objektledare", "Postdoc"]
    assert jobs[0].company == "Chalmers" and jobs[0].location == "Göteborg"
    assert jobs[0].url.endswith("job_id=15264")
    assert (
        "Join us." in jobs[0].description and "- Lead" in jobs[0].description
    )
    assert jobs[1].description == ""


def test_reachmee_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "/main?",
                html("<html><title>Acme | Vacancies</title>No jobs</html>"),
            )
        ],
    )
    assert ReachMee().fetch(BOARD) == []
    routes(monkeypatch, [])  # the stub answers 404
    with pytest.raises(BoardGone):
        ReachMee().fetch(BOARD)


# Recman -----------------------------------------------------------------

SITEMAP = """<?xml version="1.0"?><urlset>
<url><loc>https://acme.recman.page/jobs</loc></url>
<url><loc>https://acme.recman.page/login</loc></url>
<url><loc>https://acme.recman.page/job/494213</loc></url>
<url><loc>https://acme.recman.page/job/494168</loc></url>
</urlset>"""


def test_recman(monkeypatch):
    posting = ld(
        title="Salesforce Engineer",
        description="<h2>About</h2><p>Build things</p>",
        datePosted="2026-11-25",
        hiringOrganization={"@type": "Organization", "name": "SFox"},
        jobLocation={
            "@type": "Place",
            "address": {"addressLocality": "Zug", "addressCountry": "CH"},
        },
    )
    routes(
        monkeypatch,
        [
            ("sitemap.xml", html(SITEMAP)),
            ("/job/494213", html(f"<html>{posting}</html>")),
            ("/job/494168", html("<html>no data</html>")),
        ],
    )
    jobs = Recman().fetch("acme")
    # the posting whose page has no JSON-LD is held back until it has one
    assert [j.url for j in jobs] == ["https://acme.recman.page/job/494213"]
    j = jobs[0]
    assert j.title == "Salesforce Engineer" and j.company == "SFox"
    assert j.location == "Zug, CH" and j.posted_at == "2026-11-25"
    assert j.description.startswith("About")


def test_recman_keeps_stored_postings_without_refetch(monkeypatch):
    url = "https://acme.recman.page/job/494213"
    old = Job("recman", "acme", "Stored", "SFox", "Zug", url, "d", "Text")
    routes(monkeypatch, [("sitemap.xml", html(SITEMAP))])
    [j] = Recman().fetch("acme", {url: old})
    assert j.title == "Stored" and j.description == "Text"


def test_recman_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "sitemap.xml",
                html(
                    "<urlset><url><loc>https://a.recman.page/jobs</loc></url></urlset>"
                ),
            )
        ],
    )
    assert Recman().fetch("acme") == []
    moved = html("<html>unknown page</html>")
    moved.url = "https://nope.recman.page/unknown"
    monkeypatch.setattr("jobmcp.http.get", lambda url, **kw: moved)
    with pytest.raises(BoardGone):
        Recman().fetch("nope")


# Red Rover K12 ----------------------------------------------------------


def _rr_posting(i, **kw):
    return {
        "id": str(i),
        "name": f"Para {i}",
        "organizationName": "Central Valley School District",
        "statusId": "PUBLISHED",
        "location": {"id": "7506", "name": "Adams Elementary"},
        "activePublicOnDateUtc": "2026-12-10T08:00:00Z",
        "pausedOnDateUtc": None,
        "closedOnDateUtc": None,
        "allowsRemote": False,
        **kw,
    }


def _gql(monkeypatch, search_rows, branding=None, detail=None):
    def post(url, **kw):
        q = kw["json"]["query"]
        if "findBranding" in q:
            return FakeResp(
                {
                    "data": {
                        "jobSeekerSiteUnauthenticated": {
                            "findBranding": branding
                        }
                    }
                }
            )
        if "jobPostingById" in q:
            return FakeResp(
                {
                    "data": {
                        "jobSeekerSiteUnauthenticated": {
                            "jobPostingById": {"description": detail}
                        }
                    }
                }
            )
        return FakeResp(
            {
                "data": {
                    "jobSeekerSiteUnauthenticated": {
                        "jobPostingSearch": {"results": search_rows}
                    }
                }
            }
        )

    monkeypatch.setattr("jobmcp.http.post", post)


def test_redrover(monkeypatch):
    rows = [
        _rr_posting(1),
        _rr_posting(2, allowsRemote=True),
        _rr_posting(3, pausedOnDateUtc="2020-01-01T00:00:00Z"),
        _rr_posting(4, pausedOnDateUtc="2999-01-01T00:00:00Z"),
        _rr_posting(5, statusId="DRAFT"),
        _rr_posting(6, closedOnDateUtc="2026-01-01T00:00:00Z"),
    ]
    _gql(
        monkeypatch,
        rows,
        branding={"orgId": "1669"},
        detail="<p>Help <b>kids</b></p>",
    )
    jobs = RedRover().fetch("cvsd")
    assert [j.title for j in jobs] == ["Para 1", "Para 2", "Para 4"]
    assert jobs[0].url == "https://jobs.redroverk12.com/org/cvsd/opening/1"
    assert jobs[0].location == "Adams Elementary"
    assert jobs[1].location == "Remote Adams Elementary"
    assert jobs[0].company == "Central Valley School District"
    assert jobs[0].description == "Help kids"


def test_redrover_numeric_board_skips_branding(monkeypatch):
    _gql(monkeypatch, [], branding=None)
    assert RedRover().fetch("1669") == []  # no branding lookup needed


def test_redrover_gone(monkeypatch):
    _gql(monkeypatch, [], branding=None)
    with pytest.raises(BoardGone):
        RedRover().fetch("nope")


# SchoolSpring -----------------------------------------------------------


def test_schoolspring(monkeypatch):
    calls = []

    def get(url, **kw):
        calls.append((url, kw.get("params")))
        if url.endswith("/6014300"):
            return FakeResp(
                {
                    "value": {
                        "jobInfo": {
                            "jobId": 6014300,
                            "jobDescription": "<p>PAY GRADE J</p>",
                            "displayDate": "2026-12-13T07:00:00",
                            "employerName": "Scottsdale USD 48",
                        }
                    }
                }
            )
        return FakeResp(
            {
                "success": True,
                "value": {
                    "page": 1,
                    "size": 100,
                    "jobsList": [
                        {
                            "jobId": 6014300,
                            "employer": "Yavapai Elementary School",
                            "title": "Instructional Support Paraeducator",
                            "location": "Scottsdale, Arizona",
                            "displayDate": "2026-12-13T07:00:00",
                        }
                    ],
                },
            }
        )

    monkeypatch.setattr("jobmcp.http.get", get)
    [j] = SchoolSpring().fetch("scottsdale")
    assert calls[0][1]["domainName"] == "scottsdale.schoolspring.com"
    assert calls[0][1]["size"] == 100 and len(calls) == 2
    assert j.url == "https://scottsdale.schoolspring.com/?jobid=6014300"
    assert j.title == "Instructional Support Paraeducator"
    assert j.location == "Scottsdale, Arizona"
    assert j.company == "Scottsdale USD 48"
    assert j.description == "PAY GRADE J"


def test_schoolspring_pages_and_empty(monkeypatch):
    def get(url, **kw):
        page = (kw.get("params") or {}).get("page")
        n = 100 if page == 1 else 1
        rows = [
            {"jobId": page * 1000 + i, "title": "T", "employer": "E"}
            for i in range(n)
        ]
        return FakeResp({"value": {"jobsList": rows}})

    monkeypatch.setattr("jobmcp.http.get", get)
    prev = {}
    jobs = SchoolSpring().fetch("x", prev)
    assert len(jobs) == 101

    monkeypatch.setattr(
        "jobmcp.http.get",
        lambda url, **kw: FakeResp({"value": {"jobsList": []}}),
    )
    assert SchoolSpring().fetch("x") == []
