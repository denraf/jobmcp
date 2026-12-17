"""HigherMe, Higher CandidatePortal, HireHive, HireClick, HiringThing,
HiringRoom, InHire and InRecruiting: parsed from small fixtures shaped like
the live responses. The classes are used directly (no registry)."""

import json

import pytest

from jobmcp import http
from jobmcp.vendors.base import BoardGone
from jobmcp.vendors.hireclick import HireClick
from jobmcp.vendors.higherme import HigherMe
from jobmcp.vendors.hirehive import HireHive
from jobmcp.vendors.hiringroom import HiringRoom
from jobmcp.vendors.hiringthing import HiringThing
from jobmcp.vendors.inhire import InHire
from jobmcp.vendors.inrecruiting import InRecruiting
from jobmcp.vendors.uhigher import Uhigher

from .test_vendors import FakeResp
from .test_vendors_more import html, ld, routes


def gone(status=404):
    r = FakeResp(content=b"not found")
    r.status_code = status
    return r


@pytest.mark.parametrize(
    "cls,url,expected",
    [
        (HigherMe, "https://app.higherme.com/careers/amorino", "amorino"),
        (HigherMe, "https://app.higherme.com/careers/Amorino/289", "amorino"),
        (HigherMe, "https://app.higherme.com/jobs", None),
        (HigherMe, "https://app.higherme.com/company/careers/abc", None),
        (HigherMe, "https://api.higherme.com/classic/jobs", None),
        (Uhigher, "https://ica.uhigher.com/en/job-details?job=x", "ica"),
        (Uhigher, "https://api.uhigher.com/api/v1/jobs", None),
        (Uhigher, "https://wcs.uhigher.com/records/x.jpg", None),
        (Uhigher, "https://www.uhigher.com/", None),
        (
            HireHive,
            "https://catalyx.hirehive.com/it-validation-cqSWJo",
            "catalyx",
        ),
        (HireHive, "https://www.hirehive.com/pricing", None),
        (HireHive, "https://hirehive.com/customers", None),
        (
            HireClick,
            "https://amsautogroup.hireclick.com/jobboard/",
            "amsautogroup",
        ),
        (HireClick, "https://employers.hireclick.com/features/", None),
        (HireClick, "https://www.hireclick.com/", None),
        (HiringThing, "https://acme.hiringthing.com/job/1/x", "acme"),
        (HiringThing, "https://www.hiringthing.com/company", None),
        (HiringRoom, "https://tbo.hiringroom.com/jobs", "tbo"),
        (HiringRoom, "https://hiringroom.com/jobs/get_vacancy/ab", None),
        (HiringRoom, "https://www.hiringroom.com/", None),
        (InHire, "https://riachuelo.inhire.app/vagas", "riachuelo"),
        (InHire, "https://api.inhire.app/job-posts/public/pages", None),
        (InHire, "https://files.inhire.app/x.png", None),
        (
            InRecruiting,
            "https://inrecruiting.intervieweb.it/unico/it/career",
            "unico",
        ),
        (
            InRecruiting,
            "https://inrecruiting.intervieweb.it/colorobbia/jobs/x-720127/en/",
            "colorobbia",
        ),
        (
            InRecruiting,
            "https://inrecruiting.intervieweb.it/app.php?LAC=Colorobbia"
            "&lang=en&module=career",
            "colorobbia",
        ),
        (
            InRecruiting,
            "https://inrecruiting.intervieweb.it/css/aliasFont.css",
            None,
        ),
        (InRecruiting, "https://www.intervieweb.it/app.php", None),
    ],
)
def test_board_from_url(cls, url, expected):
    assert cls().board_from_url(url) == expected


def test_normalize_board():
    assert HireHive().normalize_board("Catalyx") == "catalyx"
    with pytest.raises(ValueError):
        HireHive().normalize_board("www")


# --- HigherMe ---------------------------------------------------------


def hm_job(jid, title, status="published"):
    return {
        "id": jid,
        "attributes": {
            "title": title,
            "summary": "<p>Join the <b>team</b></p><ul><li>Smile</li></ul>",
            "status": status,
            "salary": {"min": 17, "max": 20, "type": "hourly"},
            "updated_at": "2026-12-12T01:27:23+00:00",
        },
        "relations": {
            "location": {
                "id": "231",
                "attributes": {
                    "nickname": "Amorino - Newbury St",
                    "formatted": "249 Newbury St, Boston, MA 02116, US",
                },
            }
        },
    }


def test_higherme(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "/brands/amorino",
                FakeResp(
                    {
                        "data": {
                            "id": "amorino",
                            "attributes": {"name": "Amorino"},
                        }
                    }
                ),
            ),
            (
                "/classic/jobs",
                FakeResp(
                    {
                        "data": [
                            hm_job("289", "Counter staff"),
                            hm_job("9", "Old", "draft"),
                        ],
                        "meta": {
                            "current_page": 1,
                            "last_page": 1,
                            "total": 2,
                        },
                    }
                ),
            ),
        ],
    )
    [j] = HigherMe().fetch("amorino")
    assert j.title == "Counter staff" and j.company == "Amorino"
    assert j.url == "https://app.higherme.com/careers/amorino/289"
    assert j.location.startswith("249 Newbury St")
    assert "- Smile" in j.description and "Pay: 17-20 hourly" in j.description


def test_higherme_pages_and_gone(monkeypatch):
    pages = {
        1: {"data": [hm_job("1", "A")], "meta": {"last_page": 2}},
        2: {"data": [hm_job("2", "B")], "meta": {"last_page": 2}},
    }

    def get(url, **kw):
        if "/brands/" in url:
            return FakeResp({"data": {"attributes": {"name": "X"}}})
        return FakeResp(pages[kw["params"]["page"]])

    monkeypatch.setattr(http, "get", get)
    assert [j.title for j in HigherMe().fetch("x")] == ["A", "B"]
    monkeypatch.setattr(http, "get", lambda url, **kw: gone())
    with pytest.raises(BoardGone):
        HigherMe().fetch("nope")


def test_higherme_empty(monkeypatch):
    routes(
        monkeypatch,
        [
            ("/brands/", FakeResp({"data": {"attributes": {"name": "X"}}})),
            ("/classic/jobs", FakeResp({"data": [], "meta": {"total": 0}})),
        ],
    )
    assert HigherMe().fetch("x") == []


# --- HireHive ---------------------------------------------------------


def test_hirehive(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "/api/v1/jobs",
                FakeResp(
                    {
                        "jobs": [
                            {
                                "id": 178904,
                                "title": "IT Validation Specialist",
                                "location": "Cork",
                                "country": {"name": "Ireland", "code": "IE"},
                                "description": {
                                    "html": "<p>Validate <b>systems</b></p>",
                                    "text": "Validate systems",
                                },
                                "publishedDate": 1796998768,
                                "hostedUrl": "https://catalyx.hirehive.com/it-cqSWJo",
                            }
                        ],
                        "publishedJobsCount": 1,
                        "nextPage": None,
                    }
                ),
            )
        ],
    )
    [j] = HireHive().fetch("catalyx")
    assert j.title == "IT Validation Specialist"
    assert j.location == "Cork, Ireland" and j.posted_at == "2026-12-11"
    assert j.url == "https://catalyx.hirehive.com/it-cqSWJo"
    assert j.description == "Validate systems"


def test_hirehive_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [("/api/v1/jobs", FakeResp({"jobs": [], "nextPage": None}))],
    )
    assert HireHive().fetch("acme") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        HireHive().fetch("acme")


# --- HireClick --------------------------------------------------------

GUID = "20F70B68-7C1A-495B-8C7F-886983FCDC33"
HC_PAGE = (
    '<input type="hidden" name="ctl00$hdnOrgGuid" id="hdnOrgGuid" '
    f'value="{GUID}" />'
)
HC_URL = (
    "https://amsautogroup.hireclick.com/jb/automotive-detailer/view/242819"
)


def hc_api(jobs):
    # the live endpoint answers with a JSON document encoded as a string
    return FakeResp(json.dumps({"Settings": {}, "JobList": jobs}))


def test_hireclick(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "GetSettingsAndJobs",
                hc_api(
                    [
                        {
                            "JobTitle": "Automotive Detailer",
                            "JobURL": HC_URL,
                            "JobDescriptionShort": "Professional...",
                            "JobCity": "Pineville",
                            "JobType": "Automotive",
                        }
                    ]
                ),
            ),
            (
                "/jb/",
                html(
                    "<html>"
                    + ld(
                        title="Automotive Detailer",
                        description="<p>Detail <b>cars</b></p>",
                        datePosted="2026-05-15",
                        hiringOrganization={"name": "Automotive Management"},
                        jobLocation={
                            "address": {
                                "addressLocality": "Pineville",
                                "addressRegion": "NC",
                            }
                        },
                    )
                    + "</html>"
                ),
            ),
            ("/jobboard/", html(HC_PAGE)),
        ],
    )
    [j] = HireClick().fetch("amsautogroup")
    assert j.url == HC_URL and j.company == "Automotive Management"
    assert j.location == "Pineville, NC" and j.description == "Detail cars"


def test_hireclick_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [("GetSettingsAndJobs", hc_api([])), ("/jobboard/", html(HC_PAGE))],
    )
    assert HireClick().fetch("demo") == []
    monkeypatch.setattr(http, "get", lambda url, **kw: gone())
    with pytest.raises(BoardGone):
        HireClick().fetch("nope")


# --- HiringThing ------------------------------------------------------

HT_CARD = """
<div class="job-container" data-job-id="868542"
 data-testid="careers-job-868542">
 <div class="job-content-header"><div class="job-headline">
  <div class="job-title-and-category">
   <a class="mobile-apply-link" href="/job/868542/night-team-member">
    <h2>Men&#39;s Shelter Night Team Member</h2></a></div>
  <div class="job-location-and-category">
   <div class="job-location">
     Portland, OR
   </div></div></div></div>
 <div class="job-description">OVERVIEW Portland...</div>
</div>
"""
HT_PAGE = (
    "<html><head><title>Portland Rescue Mission Career Opportunities"
    '</title></head><body><div id="careers-page-header"></div>'
    f'<div class="jobs-list-container">{HT_CARD}{HT_CARD}</div></body></html>'
)


def test_hiringthing(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "/job/",
                html(
                    ld(
                        title="Men's Shelter Night Team Member",
                        description="<p>Serve <b>people</b></p>",
                        datePosted="2024-11-02T19:51:40-07:00",
                        hiringOrganization={"name": "Portland Rescue Mission"},
                    )
                ),
            ),
            ("hiringthing.com", html(HT_PAGE)),
        ],
    )
    [j] = HiringThing().fetch("portlandrescuemission")
    assert j.url == (
        "https://portlandrescuemission.hiringthing.com/job/868542/"
        "night-team-member"
    )
    assert j.title == "Men's Shelter Night Team Member"
    assert j.company == "Portland Rescue Mission"
    assert j.location == "Portland, OR" and j.description == "Serve people"


def test_hiringthing_empty_and_gone(monkeypatch):
    page = '<html><div id="careers-page-header"></div></html>'
    routes(monkeypatch, [("hiringthing.com", html(page))])
    assert HiringThing().fetch("acme") == []

    def moved(url, **kw):  # unknown tenants are sent on to www
        r = html("<html>home</html>")
        r.url = "https://www.hiringthing.com/"
        return r

    monkeypatch.setattr(http, "get", moved)
    with pytest.raises(BoardGone):
        HiringThing().fetch("nope")


# --- HiringRoom -------------------------------------------------------

HR_CARD = """
<a href="/jobs/get_vacancy/6b1999f803ad460de816cf08"
   class="text-decoration-none hrc-black">
 <div class="card p-3"><div class="card-body p-0">
  <h4 class="font-black m-0 mb-2 fs-20 name__vacancy">
     Life Sciences Project Manager
  </h4>
  <p class="card-text"><span class="font-weight-light">
    <i class="hr-Location-pin hrc-black"></i>
    Argentina                        </span></p>
 </div></div>
</a>
"""
HR_PAGE = (
    '<button id="x">Ver<span id="amountVacancies">1</span>vacantes</button>'
    f'<div class="vacancyDataContainer">{HR_CARD}</div>'
)
HR_DETAIL = (
    '<div id="a"><div class="hrc-fs-14 job-description-content">'
    "<p>Plan <b>projects</b></p><ul><li>Deliver</li></ul></div></div>"
)


def test_hiringroom(monkeypatch):
    routes(
        monkeypatch,
        [
            ("get_vacancy", html(HR_DETAIL)),
            ("/jobs", html(HR_PAGE)),
        ],
    )
    [j] = HiringRoom().fetch("tbo")
    assert (
        j.url
        == "https://tbo.hiringroom.com/jobs/get_vacancy/6b1999f803ad460de816cf08"
    )
    assert j.title == "Life Sciences Project Manager"
    assert j.location == "Argentina" and "- Deliver" in j.description


def test_hiringroom_empty_and_gone(monkeypatch):
    page = (
        '<span id="amountVacancies">0</span>'
        '<div class="vacancyDataContainer"></div>'
    )
    routes(monkeypatch, [("/jobs", html(page))])
    assert HiringRoom().fetch("vangwe") == []
    routes(monkeypatch, [])
    with pytest.raises(BoardGone):
        HiringRoom().fetch("nope")


# --- InHire -----------------------------------------------------------

JID = "90005d2e-f4d9-4db4-a275-213babf0a227"


def test_inhire(monkeypatch):
    seen = []

    def get(url, **kw):
        seen.append((url, kw.get("headers")))
        if url.endswith(JID):
            return FakeResp(
                {
                    "description": "<p>Atender <b>clientes</b></p>",
                    "publishedAt": "2026-12-03T21:39:38.606Z",
                    "tenantName": "Riachuelo",
                }
            )
        return FakeResp(
            {
                "tenantName": "Riachuelo",
                "jobsPage": [
                    {
                        "jobId": JID,
                        "displayName": " Atendente de Vendas I ",
                        "status": "published",
                        "workplaceType": "On-site",
                        "location": "Sao Caetano do Sul, SP, BR",
                    },
                    {
                        "jobId": "x",
                        "displayName": "Closed",
                        "status": "closed",
                    },
                ],
            }
        )

    monkeypatch.setattr(http, "get", get)
    [j] = InHire().fetch("riachuelo")
    assert j.url == f"https://riachuelo.inhire.app/vagas/{JID}"
    assert j.title == "Atendente de Vendas I" and j.company == "Riachuelo"
    assert j.description == "Atender clientes"
    assert j.posted_at.startswith("2026-12-03")
    assert all(h == {"X-Tenant": "riachuelo"} for _, h in seen)


def test_inhire_empty_and_gone(monkeypatch):
    routes(
        monkeypatch, [("pages", FakeResp({"tenantName": "X", "jobsPage": []}))]
    )
    assert InHire().fetch("x") == []
    monkeypatch.setattr(http, "get", lambda url, **kw: gone())
    with pytest.raises(BoardGone):
        InHire().fetch("nope")


# --- InRecruiting -----------------------------------------------------

IR_URL = (
    "https://inrecruiting.intervieweb.it/colorobbia/jobs/tirocinio-737118/en/"
)
IR_VACANCY = f"""
<div class="vacancy__render">
 <div class="vacancy__header"><div class="vacancy__title"><section>
  <a href="{IR_URL}">
   <h3>
     TIROCINIO per INGEGNERE
   </h3></a></section></div>
  <div class="vacancy__subtitle">
   <span class="subtitle__informations" title="Location">
     <i class="mi mi-location_on" aria-hidden="true"></i>
     <span class="sr-only">Location </span>Vinci Italia  </span>
  </div></div>
 <div class="vacancy__description text-max-2-rows">Stage...</div>
</div>
"""
IR_PAGE = (
    "<html><title>Inrecruiting | career</title><div id='tab-annunci'>"
    f"{IR_VACANCY}</div></html>"
)
IR_DETAIL = (
    '<div id="description__body"><h3 class="body__headings">Role</h3>'
    '<div class="body__text"><p>Study <b>processes</b></p></div></div>'
    '<div id="description__apply-button"></div>'
)


def test_inrecruiting(monkeypatch):
    routes(
        monkeypatch,
        [("/jobs/", html(IR_DETAIL)), ("/career", html(IR_PAGE))],
    )
    [j] = InRecruiting().fetch("colorobbia")
    assert j.url == IR_URL and j.title == "TIROCINIO per INGEGNERE"
    assert j.location == "Vinci Italia"
    assert (
        j.description.startswith("Role") and "Study processes" in j.description
    )


def test_inrecruiting_empty_and_gone(monkeypatch):
    page = "<html><title>Inrecruiting | career</title>no ads</html>"
    routes(monkeypatch, [("/career", html(page))])
    assert InRecruiting().fetch("tamini") == []
    # an unknown company gets the login page
    routes(monkeypatch, [("/career", html("<title>Inrecruiting | access"))])
    with pytest.raises(BoardGone):
        InRecruiting().fetch("nope")


# --- Higher CandidatePortal -------------------------------------------


def uh_job(guid, title, status="active"):
    return {
        "company": {"id": 49, "name": "ICA Demo", "companyDomain": "ica"},
        "jobLocation": {"id": 51, "name": {"sv": "Mora (Dalarnas)"}},
        "status": status,
        "guid": guid,
        "jobTitle": title,
        "jobDescription": "Butiksmedarbetare\n\nVi söker dig.",
    }


def test_uhigher(monkeypatch):
    seen = []

    def get(url, **kw):
        seen.append((url, kw.get("params")))
        if "company_landing_page" in url:
            return FakeResp({"data": [{"id": 49, "name": "ICA Demo"}]})
        return FakeResp(
            {
                "data": [
                    uh_job("g1", "ICA söker"),
                    uh_job("g2", "Old", "inactive"),
                ],
                "page": 1,
                "perPage": 100,
                "total": 2,
            }
        )

    monkeypatch.setattr(http, "get", get)
    [j] = Uhigher().fetch("ica")
    assert j.url == "https://ica.uhigher.com/en/job-details?job=g1"
    assert j.title == "ICA söker" and j.company == "ICA Demo"
    assert j.location == "Mora (Dalarnas)"
    assert "Vi söker dig." in j.description
    assert seen[1][1]["company"] == 49 and seen[1][1]["status"] == "active"


def test_uhigher_empty_and_gone(monkeypatch):
    routes(
        monkeypatch,
        [
            (
                "company_landing_page",
                FakeResp({"data": [{"id": 379, "name": "Coop"}]}),
            ),
            (
                "jobs_and_alternative_jobs",
                FakeResp({"data": [], "page": 1, "perPage": 100, "total": 0}),
            ),
        ],
    )
    assert Uhigher().fetch("coop") == []
    monkeypatch.setattr(http, "get", lambda url, **kw: gone())
    with pytest.raises(BoardGone):
        Uhigher().fetch("nope")
