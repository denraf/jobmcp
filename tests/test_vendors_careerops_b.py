"""Flatchr, Emply, d.vinci, Deel, EasyCruit, Factorial, AppliTrack: each is
parsed from a small fixture shaped like the live response. The classes are
used directly (registration is separate)."""

import json

import pytest

from jobmcp import http
from jobmcp.vendors.applitrack import AppliTrack
from jobmcp.vendors.base import BoardGone
from jobmcp.vendors.deel import Deel
from jobmcp.vendors.dvinci import DVinci
from jobmcp.vendors.easycruit import EasyCruit
from jobmcp.vendors.emply import Emply
from jobmcp.vendors.factorial import Factorial
from jobmcp.vendors.flatchr import Flatchr

from .test_vendors import FakeResp
from .test_vendors_more import html, routes

CASES = [
    (Flatchr, "https://careers.flatchr.io/fr/company/flatchr/", "flatchr"),
    (
        Flatchr,
        "https://careers.flatchr.io/company/EloEnergie.json",
        "eloenergie",
    ),
    (Flatchr, "https://careers.flatchr.io/vacancy/abc-job", None),
    (Flatchr, "https://careers.flatchr.io/company", None),
    (Flatchr, "https://www.flatchr.io/company/flatchr", None),
    (Emply, "https://peak-wind.career.emply.com/ad/x/65t8w6", "peak-wind"),
    (Emply, "https://career.emply.com/", None),
    (Emply, "https://a.b.career.emply.com/", None),
    (DVinci, "https://ofa.dvinci-hr.com/de/jobs/30193/x", "ofa"),
    (DVinci, "https://www.dvinci-hr.com/", None),
    (Deel, "https://jobs.deel.com/dfns", "dfns"),
    (Deel, "https://jobs.deel.com/dfns/job-details/d980", "dfns"),
    (Deel, "https://jobs.deel.com/", None),
    (Deel, "https://www.deel.com/careers", None),
    (EasyCruit, "https://eviny.easycruit.com/vacancy/3683295/2", "eviny"),
    (EasyCruit, "https://www.easycruit.com/", None),
    (
        Factorial,
        "https://thoth-ai-portugal.factorialhr.pt/job_posting/x-1",
        "thoth-ai-portugal",
    ),
    (Factorial, "https://irisai.factorial.com/", "irisai"),
    (Factorial, "https://acme.factorialhr.com/apply/x-1", "acme"),
    (Factorial, "https://app.factorialhr.com/", None),
    (Factorial, "https://docs.factorialhr.com/api/v1", None),
    (Factorial, "https://factorialhr.com/", None),
    (
        AppliTrack,
        "https://www.applitrack.com/avonlake/onlineapp/default.aspx",
        "avonlake",
    ),
    (
        AppliTrack,
        "https://www.applitrack.com/Resa/OnlineApp/JobPostings/view.asp",
        "resa",
    ),
    (AppliTrack, "https://www.applitrack.com/", None),
    (AppliTrack, "https://www.applitrack.com/avonlake/other", None),
]


@pytest.mark.parametrize("cls,url,expected", CASES)
def test_board_from_url(cls, url, expected):
    assert cls().board_from_url(url) == expected


def posts(monkeypatch, table):
    """Like routes(), for POST as well."""
    routes(monkeypatch, table)
    monkeypatch.setattr(http, "post", http.get)


def not_found(monkeypatch):
    r = FakeResp(content=b"nope")
    r.status_code = 404
    monkeypatch.setattr(http, "get", lambda *a, **k: r)
    monkeypatch.setattr(http, "post", lambda *a, **k: r)


# Flatchr ---------------------------------------------------------------

FLATCHR = {
    "items": [
        {
            "published": True,
            "status": "published",
            "vacancy": {
                "slug": "r8q3-account-executive",
                "title": "Account Executive ",
                "description": "<h3>Join us</h3><p>SaaS</p>",
                "mission": "<ul><li>Sell</li></ul>",
                "profile": "<p>You</p>",
                "salary": 45000,
                "salary_max": 60000,
                "currency": "EUR",
                "show_salary": True,
                "start_date": "2026-12-10T10:21:57.000Z",
                "address": {
                    "locality": "Boulogne-Billancourt",
                    "country": "France",
                },
                "company": {"name": "Flatchr"},
            },
        },
        {
            "published": False,
            "vacancy": {"slug": "draft", "title": "Draft"},
        },
    ]
}


def test_flatchr(monkeypatch):
    routes(monkeypatch, [("company/flatchr.json", FakeResp(FLATCHR))])
    [j] = Flatchr().fetch("flatchr")
    assert j.title == "Account Executive"
    assert j.company == "Flatchr"
    assert j.location == "Boulogne-Billancourt, France"
    assert j.url == "https://careers.flatchr.io/vacancy/r8q3-account-executive"
    assert "Join us" in j.description and "- Sell" in j.description
    assert j.description.endswith("Salary: 45000-60000 EUR")


def test_flatchr_empty_board(monkeypatch):
    routes(monkeypatch, [("company/x.json", FakeResp({"items": []}))])
    assert Flatchr().fetch("x") == []


def test_flatchr_gone(monkeypatch):
    not_found(monkeypatch)
    with pytest.raises(BoardGone):
        Flatchr().fetch("nope")
    # some unknown slugs answer 200 with an HTML "not found" page
    page = FakeResp(content=b"<section>notFound</section>")
    page._d = None

    def bad_json():
        raise ValueError("not json")

    page.json = bad_json
    routes(monkeypatch, [("company/mairie.json", page)])
    with pytest.raises(BoardGone):
        Flatchr().fetch("mairie")


# Emply -----------------------------------------------------------------


def emply_vacancy(**kw):
    return {
        "title": "AI Engineer ",
        "titleAsUrl": "ai-engineer",
        "shortId": "65t8w6",
        "talentPool": False,
        "location": "Taiwan",
        "published": "2026-12-04T10:49:36.9742584Z",
        "directLink": None,
        "externalCseAdLink": None,
        "translations": [
            {"title": "AI Engineer ", "content": "<p>Build <b>agents</b></p>"}
        ],
        **kw,
    }


def test_emply(monkeypatch):
    data = {
        "count": 2,
        "vacancies": [
            emply_vacancy(),
            emply_vacancy(title="Unsolicited", talentPool=True),
        ],
    }
    posts(monkeypatch, [("get-page", FakeResp(data))])
    [j] = Emply().fetch("peak-wind")
    assert j.title == "AI Engineer"
    assert j.url == "https://peak-wind.career.emply.com/ad/ai-engineer/65t8w6"
    assert j.location == "Taiwan" and j.description == "Build agents"


def test_emply_pages_until_count(monkeypatch):
    sent = []

    def post(url, **kw):
        sent.append(kw["json"]["offset"])
        n = 100 if kw["json"]["offset"] == 0 else 20
        return FakeResp(
            {"count": 120, "vacancies": [emply_vacancy() for _ in range(n)]}
        )

    monkeypatch.setattr(http, "post", post)
    assert len(Emply().fetch("big")) == 120
    assert sent == [0, 100]


def test_emply_external_link(monkeypatch):
    v = emply_vacancy(externalCseAdLink="https://elsewhere.example/job/1")
    posts(
        monkeypatch, [("get-page", FakeResp({"count": 1, "vacancies": [v]}))]
    )
    assert Emply().fetch("x")[0].url == "https://elsewhere.example/job/1"


def test_emply_empty_and_gone(monkeypatch):
    posts(monkeypatch, [("get-page", FakeResp({"count": 0, "vacancies": []}))])
    assert Emply().fetch("cadeler") == []
    # a tenant that does not exist answers with a marketing page, not JSON
    page = FakeResp(content=b"<html>")
    page.json = lambda: (_ for _ in ()).throw(ValueError("html"))
    posts(monkeypatch, [("get-page", page)])
    with pytest.raises(BoardGone):
        Emply().fetch("nope")


# d.vinci ---------------------------------------------------------------

DVINCI = [
    {
        "position": "Ausbildung zum Industriekaufmann (m/w/d)",
        "jobPublicationURL": "https://ofa.dvinci-hr.com/de/jobs/30193/x",
        "startDate": None,
        "introduction": "<p>Werde Teil</p>",
        "tasks": "<style>a{color:red}</style><ul><li>Buchen</li></ul>",
        "profile": None,
        "weOffer": "<p>30 Tage Urlaub</p>",
        "jobOpening": {
            "location": "Bamberg",
            "locations": [{"name": "Bamberg"}, {"name": "Bamberg"}],
            "orgUnit": {"name": "Ofa Bamberg GmbH"},
        },
    },
    {"position": "No link", "jobPublicationURL": None},
]


def test_dvinci(monkeypatch):
    routes(monkeypatch, [("list.json", FakeResp(DVINCI))])
    [j] = DVinci().fetch("ofa")
    assert j.company == "Ofa Bamberg GmbH" and j.location == "Bamberg"
    assert j.url.startswith("https://ofa.dvinci-hr.com/de/jobs/30193")
    assert j.description == "Werde Teil\n\n- Buchen\n\n30 Tage Urlaub"


def test_dvinci_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("list.json", FakeResp([]))])
    assert DVinci().fetch("ofa") == []
    not_found(monkeypatch)
    with pytest.raises(BoardGone):
        DVinci().fetch("nope")


# Deel ------------------------------------------------------------------


def deel_page(postings, rows="", settings=True):
    """A page whose flight payload holds `postings` and the text `rows`."""
    flight = ""
    if settings:
        flight += (
            '8:["$","$L33",null,{"careerPageSettings":{"urlSlug":"dfns",'
            '"preferredOrganizationName":"DFNS"}}]\n'
        )
    if postings is not None:
        flight += f'9:{{"jobPostings":{json.dumps(postings)},"orgSlug":"x"}}\n'
    flight += rows
    return html(
        "<html><script>self.__next_f.push([1,"
        + json.dumps(flight)
        + "])</script></html>"
    )


def test_deel(monkeypatch):
    body = "<h2>Senior Engineer</h2><p>Café ☕ and more</p>"
    size = format(len(body.encode()), "x")
    posting = {
        "id": "d980",
        "title": "Senior Engineer, US",
        "richtextDescription": "$3b",
        "createdAt": "2026-02-16T21:13:32.717Z",
        "job": {
            "workArrangementEnum": "REMOTE",
            "jobLocations": [
                {
                    "location": {
                        "name": "New York",
                        "country": {"name": "United States"},
                    }
                }
            ],
        },
    }
    inline = dict(posting, id="e1", richtextDescription="<p>Inline</p>")
    page = deel_page([posting, inline], f"3b:T{size},{body}\n4:[1]\n")
    routes(monkeypatch, [("jobs.deel.com/dfns", page)])
    a, b = Deel().fetch("dfns")
    assert a.title == "Senior Engineer, US" and a.company == "DFNS"
    assert a.location == "Remote New York, United States"
    assert a.url == "https://jobs.deel.com/dfns/job-details/d980"
    assert a.description == "Senior Engineer\n\nCafé ☕ and more"
    assert b.description == "Inline"


def test_deel_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("jobs.deel.com/dfns", deel_page([]))])
    assert Deel().fetch("dfns") == []
    # "Job Board Not Found": a 200 page without the career page settings
    routes(monkeypatch, [("jobs.deel.com/x", deel_page(None, settings=False))])
    with pytest.raises(BoardGone):
        Deel().fetch("x")


# EasyCruit -------------------------------------------------------------

EASYCRUIT = """<?xml version="1.0" encoding="UTF-8"?>
<VacancyList generated="2026-12-13T16:15:38" xmlns="urn:EasyCruit">
<Vacancy id="3683295" date_start="2026-12-01" date_end="2027-12-15">
<Versions><Version language="nb"><Title>Fagansvarlig KI-utvikler</Title>
<AlternativeCompanyName>Eviny Fornybar</AlternativeCompanyName>
<Location>Bergen</Location></Version></Versions>
<Departments><Department id="242967"><Name>Eviny</Name>
<VacancyURL>https://eviny.easycruit.com/vacancy/3683295/242967</VacancyURL>
</Department></Departments></Vacancy>
<Vacancy id="1" date_start="2026-12-01"><Versions><Version language="nb">
<Title>No page</Title></Version></Versions></Vacancy>
</VacancyList>"""

EC_PAGE = (
    '<body><div class="twelve columns"><div class="jd-description">'
    "<p>Vil du <strong>være</strong> med?</p><p>Hands-on</p></div>"
    '<div class="after">x</div></div></body>'
)


def test_easycruit(monkeypatch):
    routes(
        monkeypatch,
        [
            ("list.xml", html(EASYCRUIT)),
            ("/vacancy/3683295/242967", html(EC_PAGE)),
        ],
    )
    [j] = EasyCruit().fetch("eviny")
    assert j.title == "Fagansvarlig KI-utvikler"
    assert j.company == "Eviny Fornybar" and j.location == "Bergen"
    assert j.url == "https://eviny.easycruit.com/vacancy/3683295/242967"
    assert j.posted_at == "2026-12-01"
    assert j.description == "Vil du være med?\n\nHands-on"


def test_easycruit_keeps_previous_text(monkeypatch):
    routes(monkeypatch, [("list.xml", html(EASYCRUIT))])  # page: 404
    url = "https://eviny.easycruit.com/vacancy/3683295/242967"
    old = EasyCruit().fetch("eviny")[0]
    old.description = "stored"
    [j] = EasyCruit().fetch("eviny", {url: old})
    assert j.description == "stored"


def test_easycruit_empty_and_gone(monkeypatch):
    empty = '<VacancyList xmlns="urn:EasyCruit"/>'
    routes(monkeypatch, [("list.xml", html(empty))])
    assert EasyCruit().fetch("x") == []
    not_found(monkeypatch)
    with pytest.raises(BoardGone):
        EasyCruit().fetch("x")


# Factorial -------------------------------------------------------------


def factorial_item(url, title, team="Support"):
    return (
        "<li class='job-offer-item w-full' data-controller='job-postings' "
        f"data-job-postings-url='{url}' role='button'>"
        f'<div class="text-sm font-bold text-left">\n{title}\n\n</div>'
        f'<div class="text-sm text-left">{team}</div></li>'
    )


FACTORIAL = (
    '<h1 class="text-xl4">Thoth AI Portugal\n\n</h1>'
    "<div data-target='job-filters.officeGroup'>"
    '<h3 class="text-xl">Lisboa\n\n</h3><ul>'
    + factorial_item(
        "https://t.factorialhr.pt/job_posting/turkish-338747",
        "Turkish Specialist",
    )
    + '</ul><h3 class="text-xl">Barcelona</h3><ul>'
    + factorial_item(
        "https://t.factorialhr.pt/job_posting/italian-338748",
        "Italian &amp; Co",
    )
    + "</ul></div>"
)

FJ_PAGE = (
    "<div class='styledText'><p>Please send your CV</p>"
    '<ul class="f1-bullet-list"><li><p>Turkish</p></li></ul></div>'
    "<div class='other'>Apply</div>"
)


def test_factorial(monkeypatch):
    routes(
        monkeypatch,
        [
            ("turkish-338747", html(FJ_PAGE)),
            ("t.factorialhr.com/", html(FACTORIAL)),
        ],
    )
    a, b = Factorial().fetch("t")
    assert (a.title, a.location) == ("Turkish Specialist", "Lisboa")
    assert (b.title, b.location) == ("Italian & Co", "Barcelona")
    assert a.company == "Thoth AI Portugal"
    assert a.url == "https://t.factorialhr.pt/job_posting/turkish-338747"
    assert a.description == "Please send your CV\n\n- Turkish"
    assert b.description == ""  # its page was not found


def test_factorial_empty_and_gone(monkeypatch):
    page = "<h1>Iris.ai</h1><div data-target='job-filters.officeGroup'></div>"
    routes(monkeypatch, [("irisai", html(page))])
    assert Factorial().fetch("irisai") == []
    not_found(monkeypatch)
    with pytest.raises(BoardGone):
        Factorial().fetch("nope")


# AppliTrack ------------------------------------------------------------


def applitrack_js(*postings):
    """The script the way AppliTrack prints it: HTML in document.write."""
    body = (
        "<div id='AppliTrackOutput'><div id='AppliTrackListContent'>"
        + "".join(postings)
        + "</div></div>"
    )
    esc = body.replace("\\", "\\\\").replace("'", "\\'")
    # the real script cuts the string in the middle of a posting
    half = len(esc) // 2
    return (
        "var VacanciesAreOnThisPage = true\n"
        f"document.write('{esc[:half]}');\n"
        f"document.write('{esc[half:]}');\n"
    )


def applitrack_post(job_id, title, **extra):
    fields = "".join(
        f'<li><span class="label" >{k}:</span><br/>&nbsp;&nbsp;'
        f'<span class="normal">{v}</span><br/><br/></li>'
        for k, v in extra.items()
    )
    return (
        f"<p align=center id='p{job_id}_h'>Openings</p>"
        f"<ul class='postingsList' id='p{job_id}_'>"
        "<table class='title'><tr><td id='wrapword' style='width: 950px;'>"
        f"{title}</td><td><span class='title2'> JobID: {job_id} "
        "<input type='button' value=' Apply '/></span></td></tr></table>"
        "<div style='position:relative;'>"
        "<li><span class='label'>Position Type:</span><br/>&nbsp;&nbsp;"
        "<span class='normal'>Athletics/</span></li>"
        '<li><span class="label" >Date Posted:</span><br/>&nbsp;&nbsp;'
        '<span class="normal">9/29/2026</span><br/><br/></li>'
        '<li><span class="label" >Location:</span><br/>&nbsp;&nbsp;'
        '<span class="normal">Avon Lake High School</span></li>'
        f"{fields}"
        '<span class="label" >Additional Information: &nbsp;</span>'
        f"<span id='DescriptionText{job_id}_' style='display:none;'>"
        '<span class="normal"><p>Spring <b>2027</b> coach</p></span>'
        "<br /><img src='https://www.applitrack.com/clear.gif'><br /></span>"
        "<a href='x'>I thought you would be interested in an employment "
        "opportunity I found at Avon Lake City School District. The "
        f"position is {title}. Please click</a></div></ul>"
    )


def test_applitrack(monkeypatch):
    js = applitrack_js(
        applitrack_post(
            1435, "Track Coach", **{"Closing Date": "Until Filled"}
        ),
        applitrack_post(1436, "Flag Football Coach"),
    )
    page = FakeResp(content=js.encode("cp1252"))
    routes(monkeypatch, [("avonlake/OnlineApp/JobPostings/Output.asp", page)])
    a, b = AppliTrack().fetch("avonlake")
    assert a.title == "Track Coach" and b.title == "Flag Football Coach"
    assert a.company == "Avon Lake City School District"
    assert a.location == "Avon Lake High School"
    assert a.posted_at == "9/29/2026"
    assert a.url == (
        "https://www.applitrack.com/avonlake/onlineapp/default.aspx"
        "?all=1&AppliTrackJobId=1435&AppliTrackLayoutMode=detail"
        "&AppliTrackViewPosting=1"
    )
    assert a.description == ("Closing date: Until Filled\n\nSpring 2027 coach")


def test_applitrack_empty_and_gone(monkeypatch):
    page = FakeResp(content=applitrack_js().encode())
    routes(monkeypatch, [("Output.asp", page)])
    assert AppliTrack().fetch("avonlake") == []
    not_found(monkeypatch)
    with pytest.raises(BoardGone):
        AppliTrack().fetch("nope")
