"""Jobylon, Keka, Kula, Lucca, NEOGOV, Odoo and onlyfy: each is parsed from a
small fixture shaped like the live response. The classes are used directly
(they are registered by the lead)."""

import json

import pytest

from jobmcp import http
from jobmcp.vendors.base import BoardGone, SoftBlocked
from jobmcp.vendors.jobylon import Jobylon
from jobmcp.vendors.keka import Keka
from jobmcp.vendors.kula import Kula
from jobmcp.vendors.lucca import Lucca
from jobmcp.vendors.neogov import Neogov
from jobmcp.vendors.odoo import Odoo
from jobmcp.vendors.onlyfy import Onlyfy

from .test_vendors import FakeResp
from .test_vendors_more import html, ld, routes


def not_found():
    r = FakeResp(content=b"Not found")
    r.status_code = 404
    return r


@pytest.mark.parametrize(
    "vendor,url,expected",
    [
        (
            Jobylon,
            "https://cdn.jobylon.com/jobs/companies/1234/embed/v2/",
            "1234",
        ),
        (Jobylon, "https://emp.jobylon.com/companies/2420-lyko/", "2420"),
        (Jobylon, "https://emp.jobylon.com/companies/6/", "6"),
        (Jobylon, "https://emp.jobylon.com/jobs/400259-skanska-x/", None),
        (Jobylon, "https://cdn.jobylon.com/js/app.js", None),
        (Jobylon, "https://www.jobylon.com/pricing", None),
        (Keka, "https://jupiter.keka.com/careers", "jupiter"),
        (
            Keka,
            "https://jupiter.keka.com/careers/jobdetails/148286",
            "jupiter",
        ),
        (Keka, "https://jupiter.keka.com/hr/login", None),
        (Keka, "https://www.keka.com/careers", None),
        (Kula, "https://careers.kula.ai/deepscribe", "deepscribe"),
        (
            Kula,
            "https://careers.kula.ai/deepscribe/62583-ai-engineer",
            "deepscribe",
        ),
        (Kula, "https://careers.kula.ai/", None),
        (Kula, "https://kula.ai/careers", None),
        (Lucca, "https://jobs.world.luccasoftware.com/Lucca", "lucca"),
        (
            Lucca,
            "https://jobs.world.luccasoftware.com/vates-sas/psirt-x-1",
            "vates-sas",
        ),
        (Lucca, "https://jobs.world.luccasoftware.com/", None),
        (Lucca, "https://www.luccasoftware.com/fr", None),
        (Neogov, "https://www.governmentjobs.com/careers/ventura", "ventura"),
        (
            Neogov,
            "https://www.schooljobs.com/careers/powayusd/jobs/1/x",
            "powayusd",
        ),
        (Neogov, "https://www.governmentjobs.com/careers/home/index", None),
        (Neogov, "https://www.governmentjobs.com/jobs/12345", None),
        (Neogov, "https://www.schooljobs.com/", None),
        (Odoo, "https://gkist-eg.odoo.com/jobs", "gkist-eg"),
        (Odoo, "https://gkist-eg.odoo.com/jobs/page/2", "gkist-eg"),
        (Odoo, "https://gkist-eg.odoo.com/shop", None),
        (Odoo, "https://www.odoo.com/jobs", None),
        (Odoo, "https://a.b.odoo.com/jobs", None),
        (Onlyfy, "https://dsw21.onlyfy.jobs/en", "dsw21"),
        (Onlyfy, "https://dsw21.onlyfy.jobs/job/uz35nuiea7", "dsw21"),
        (Onlyfy, "https://www.onlyfy.jobs/", None),
        (Onlyfy, "https://onlyfy.jobs/", None),
    ],
)
def test_board_from_url(vendor, url, expected):
    assert vendor().board_from_url(url) == expected


def test_jobylon_board_must_be_a_number():
    assert Jobylon().normalize_board(" 2420/ ") == "2420"
    with pytest.raises(ValueError):
        Jobylon().normalize_board("lyko")


JOBYLON_JOB = """
            {
                id: '%(id)s',
                url: '/jobs/%(id)s-x/',
                title: '%(title)s',
                company: 'Sk\\u00e5nska Byggvaror',
                company_id: '1234',
                klass: {
                    'job-id-%(id)s': true,
                },
                layers: {
                },
                    locations: [
                            'Ängelholm',
                    ],
                    locations_text: 'Ängelholm',
                workspace: 'Arbete på plats',
                summary: 'None',
                to_date: '31 januari 2027',
                published_date: '27 november 2026',
                is_internal: %(internal)s
            },
"""


def jobylon_page(*jobs):
    body = "".join(JOBYLON_JOB % j for j in jobs)
    return html(
        "<html><body><script>JBL.embed_v2['locations'] = ['x'];\n"
        f"JBL.embed_v2['jobs'] = [{body}];</script></body></html>"
    )


def test_jobylon(monkeypatch):
    posting = ld(
        title="Chef Kundservice",
        description="<p>Om rollen</p>",
        datePosted="2026-11-27T13:04:04+00:00",
        hiringOrganization={"@type": "Organization", "name": "Skånska"},
    )
    routes(
        monkeypatch,
        [
            (
                "/embed/v2/",
                jobylon_page(
                    {
                        "id": "400259",
                        "title": "Chef \\u0026 Co",
                        "internal": "false",
                    },
                    {"id": "400260", "title": "Internal", "internal": "true"},
                ),
            ),
            ("emp.jobylon.com/jobs/400259", html(posting)),
        ],
    )
    [j] = Jobylon().fetch("1234")
    assert j.url == "https://emp.jobylon.com/jobs/400259-x/"
    assert j.title == "Chef Kundservice"
    assert j.company == "Skånska" and j.location == "Ängelholm"
    assert j.description == "Om rollen" and j.posted_at.startswith(
        "2026-11-27"
    )


def test_jobylon_empty_and_gone(monkeypatch):
    routes(monkeypatch, [("/embed/v2/", jobylon_page())])
    assert Jobylon().fetch("495") == []
    routes(monkeypatch, [("/embed/v2/", not_found())])
    with pytest.raises(BoardGone):
        Jobylon().fetch("99999999")
    routes(monkeypatch, [("/embed/v2/", html("<html>blocked</html>"))])
    with pytest.raises(SoftBlocked):
        Jobylon().fetch("1")


UUID = "b5279857-cf81-4dde-a215-fc48957ee2b5"
KEKA_SHELL = (
    "<html><head><title>Careers at Jupiter Money</title></head><body><script>"
    f"fetch('/ats/documents/{UUID}/careerportal/18096d.html')</script>"
    "</body></html>"
)


def test_keka(monkeypatch):
    jobs = [
        {
            "id": 148284,
            "title": "Director - Legal &amp; Compliance",
            "description": (
                "<div><strong>About</strong></div><ul><li>Law</li></ul>"
            ),
            "jobLocations": [
                {
                    "name": "Europa",
                    "city": "Bengaluru",
                    "state": "KA",
                    "countryName": "India",
                }
            ],
            "publishedOn": "2026-11-24T11:41:25.387Z",
        },
        {
            "id": 148286,
            "title": "Analyst",
            "description": "",
            "jobLocations": [],
        },
    ]
    routes(
        monkeypatch,
        [
            (f"/embedjobs/default/active/{UUID}", FakeResp(jobs)),
            ("/careers", html(KEKA_SHELL)),
        ],
    )
    a, b = Keka().fetch("jupiter")
    assert a.title == "Director - Legal & Compliance"
    assert a.company == "Jupiter Money"
    assert a.location == "Bengaluru, KA, India"
    assert a.url == "https://jupiter.keka.com/careers/jobdetails/148284"
    assert "Law" in a.description and a.posted_at.startswith("2026-11-24")
    assert b.location == ""


def test_keka_empty_gone_and_blocked(monkeypatch):
    routes(
        monkeypatch,
        [(f"active/{UUID}", FakeResp([])), ("/careers", html(KEKA_SHELL))],
    )
    assert Keka().fetch("jupiter") == []
    routes(monkeypatch, [("/careers", html("<title>Invalid Tenant</title>"))])
    with pytest.raises(BoardGone):
        Keka().fetch("nope")
    routes(monkeypatch, [("/careers", html("<html>captcha</html>"))])
    with pytest.raises(SoftBlocked):
        Keka().fetch("jupiter")


KULA_LIST = """<html><body><script type="application/ld+json">
{"@context":"https://schema.org/","@type":"Organization","name":"DeepScribe ",
"url":"https://www.deepscribe.ai/"}</script>
<div class="chakra-stack css-gl7rzq"><div class="chakra-stack css-n3uhkm">
<div class="chakra-stack css-1ey9w6j"><p class="chakra-text css-hqxkdi">AI
Engineer</p><div class="css-k008qs"><p class="chakra-text css-de2tee"><span
class="chakra-text css-de2tee">AI/ML<!-- --> </span> &bull; United States
<!-- --> &bull; Full time<!-- --> &bull; Remote</p></div></div>
<a class="chakra-link css-1q93oif"
href="/deepscribe/62583-ai-engineer"><span><span>Apply</span></span></a>
</div></div>
<div class="chakra-stack css-gl7rzq"><div class="chakra-stack css-n3uhkm">
<div class="chakra-stack css-1ey9w6j"><p class="chakra-text css-hqxkdi">
Product Designer</p>
<div class="css-k008qs"><p class="chakra-text css-de2tee"><span
class="chakra-text css-de2tee">Design<!-- --> </span> &bull; New York
<!-- --> &bull; Full time</p></div></div>
<a class="chakra-link css-1q93oif"
href="/deepscribe/54328-product-designer"><span>Apply</span></a></div></div>
</body></html>"""


def test_kula(monkeypatch):
    posting = ld(
        title="AI Engineer",
        description="<h3>About</h3><p>Agents.</p>",
        datePosted="2026-10-14T14:25:01.000Z",
    )
    routes(
        monkeypatch,
        [
            ("/deepscribe/62583", html(posting)),
            ("/deepscribe/54328", not_found()),
            ("careers.kula.ai/deepscribe", html(KULA_LIST)),
        ],
    )
    a, b = Kula().fetch("deepscribe")
    assert a.url == "https://careers.kula.ai/deepscribe/62583-ai-engineer"
    assert a.title == "AI Engineer" and a.company == "DeepScribe"
    assert a.location == "Remote United States"
    assert "Agents." in a.description
    assert b.title == "Product Designer" and b.location == "New York"
    assert b.description == ""  # its page failed: the posting is still listed


def test_kula_empty_gone_and_blocked(monkeypatch):
    page = "<html><link href='https://careers-cdn.kula.ai/x.css'></html>"
    routes(monkeypatch, [("careers.kula.ai/x", html(page))])
    assert Kula().fetch("x") == []
    routes(monkeypatch, [("careers.kula.ai/x", not_found())])
    with pytest.raises(BoardGone):
        Kula().fetch("x")
    routes(monkeypatch, [("careers.kula.ai/x", html("<html>hi</html>"))])
    with pytest.raises(SoftBlocked):
        Kula().fetch("x")


LUCCA_LIST = """<html><body class="jobBoard"><header class="jobBoard-header">
<img
    class="jobBoard-header-logo"
    src="https://s3.example/logo.webp"
    alt="Vates SAS"
    loading="lazy"/></header><main>
<ul class="jobBoard-offers-list pr-u-listReset">
<li class="jobBoard-offers-item card mod-action">
 <div class="jobBoard-offers-item-header"><h3 class="card-title">
  <a
    class="jobBoard-offers-item-link card-link"
    href="/vates-sas/psirt-analyst-48994ce8">
    PSIRT Analyst
  </a></h3></div>
 <div class="jobBoard-offers-item-tags">
  <span class="tag palette-glacier">10 Esp Andry Farcy, 38000 Grenoble</span>
  <span class="tag palette-lime">CDI</span></div>
</li>
<li class="jobBoard-offers-item card mod-action">
 <h3><a
    class="jobBoard-offers-item-link card-link"
    href="/vates-sas/chief-of-staff-1a2b">Chief of Staff (H/F)</a></h3>
 <span class="tag palette-glacier">T&#xE9;l&#xE9;travail, France</span>
</li></ul></main></body></html>"""

LUCCA_JOB = """<html><body><main class="jobOffer-main"><article>
<header class="jobOffer-article-header">
<div class="jobOffer-article-company pr-u-h1">Vates SAS</div>
<h1 class="jobOffer-article-title"
 data-testid="job-offer-title">PSIRT Analyst</h1>
<span class="tag" data-testid="job-offer-location">Grenoble, France</span>
</header>
<div class="jobOffer-article-content textFlow"><h2>Descriptif</h2>
<p data-testid="job-offer-description"><p>Triage <b>CVEs</b></p></p>
<div class="inner"><ul><li>Python</li></ul></div></div></article></main>
</body></html>"""


def test_lucca(monkeypatch):
    routes(
        monkeypatch,
        [
            ("/vates-sas/psirt-analyst", html(LUCCA_JOB)),
            ("/vates-sas/chief-of-staff", not_found()),
            ("luccasoftware.com/vates-sas", html(LUCCA_LIST)),
        ],
    )
    a, b = Lucca().fetch("vates-sas")
    assert a.url == (
        "https://jobs.world.luccasoftware.com/vates-sas/psirt-analyst-48994ce8"
    )
    assert a.title == "PSIRT Analyst" and a.company == "Vates SAS"
    assert a.location == "Grenoble, France"
    assert "Triage" in a.description and "Python" in a.description
    assert b.title == "Chief of Staff (H/F)"
    assert b.location == "Télétravail, France"
    assert b.company == "Vates SAS"


def test_lucca_empty_gone_and_blocked(monkeypatch):
    page = (
        '<body class="jobBoard"><p class="jobBoard-offers-empty">'
        "There are no job vacancies at the moment.</p></body>"
    )
    routes(monkeypatch, [("luccasoftware.com/precise", html(page))])
    assert Lucca().fetch("precise") == []
    routes(monkeypatch, [("luccasoftware.com/precise", not_found())])
    with pytest.raises(BoardGone):
        Lucca().fetch("precise")
    routes(monkeypatch, [("luccasoftware.com/precise", html("<html/>"))])
    with pytest.raises(SoftBlocked):
        Lucca().fetch("precise")


def neogov_item(job_id, title, where):
    return f"""
<li class="list-item" data-job-id="{job_id}">
  <h3 class="job-item-link-container">
    <a aria-label="{title} Link will be opened in a flyout."
       class="item-details-link" data-department-name="Health"
       href="/careers/ventura/jobs/{job_id}/{title.lower().replace(" ", "-")}"
       rel="">{title}</a>
  </h3>
  <ul class="list-meta">
    <li>{where}</li>
    <li>Full-Time Regular <span>-</span> $67,923.97 Annually</li>
  </ul>
  <div class="share-container">
    <a href="/careers/ventura/jobs/{job_id}/share">share</a>
  </div>
</li>"""


def neogov_page(total, *items):
    return html(
        '<div class="listing-title"><span id="job-postings-number">'
        f"{total}</span> Job Postings found</div>"
        '<ul class="unstyled search-results-listing-container">'
        + "".join(neogov_item(*i) for i in items)
        + "</ul>"
    )


NEOGOV_POSTING = (
    '<html><script type="application/ld&#x2B;json">'
    + json.dumps(
        {
            "@context": "https://schema.org/",
            "@type": "JobPosting",
            "title": "Biomedical Technician",
            "description": (
                "&lt;p&gt;Repairs &lt;b&gt;devices&lt;/b&gt;&lt;/p&gt;"
            ),
            "datePosted": "2026-10-20",
            "hiringOrganization": {
                "@type": "Organization",
                "name": "Ventura County",
            },
            "jobLocation": {
                "@type": "Place",
                "address": {
                    "addressLocality": "Ventura",
                    "addressRegion": "CA",
                },
            },
        }
    )
    + "</script></html>"
)


def test_neogov(monkeypatch):
    routes(
        monkeypatch,
        [
            ("/jobs/5500711/", html(NEOGOV_POSTING)),
            ("/jobs/5518921/", not_found()),
            (
                "/careers/ventura?page=1",
                neogov_page(
                    2,
                    (5500711, "Biomedical Technician", "Ventura, CA"),
                    (5518921, "Case Aide", "Oxnard, CA"),
                ),
            ),
        ],
    )
    a, b = Neogov().fetch("ventura")
    assert a.url == (
        "https://www.governmentjobs.com/careers/ventura/jobs/5500711/"
        "biomedical-technician"
    )
    assert a.title == "Biomedical Technician" and a.company == "Ventura County"
    assert a.description == "Repairs devices" and a.posted_at == "2026-10-20"
    assert a.location == "Ventura, CA, US" or "Ventura" in a.location
    assert b.title == "Case Aide" and b.location == "Oxnard, CA"
    assert b.company == "ventura"


def test_neogov_pages_follow_the_redirect_host(monkeypatch):
    asked = []

    def get(url, **kw):
        asked.append(url)
        if "/jobs/" in url:
            return not_found()
        n = int(url.split("page=")[1].split("&")[0])
        first = (10 * n + 1, f"Job {n}a", "X"), (10 * n + 2, f"Job {n}b", "X")
        r = neogov_page(4, *first)
        # governmentjobs.com sends this agency to schooljobs.com, dropping
        # the query
        r.url = "https://www.schooljobs.com/careers/ventura"
        if "schooljobs" in url:
            r.url = url
        return r

    monkeypatch.setattr(http, "get", get)
    jobs = Neogov().fetch("ventura")
    assert [j.title for j in jobs] == ["Job 1a", "Job 1b", "Job 2a", "Job 2b"]
    assert all("schooljobs.com" in j.url for j in jobs)
    assert (
        "https://www.schooljobs.com/careers/ventura?page=2&sort=PostingDate"
        in asked
    )


def test_neogov_empty_gone_and_blocked(monkeypatch):
    routes(monkeypatch, [("/careers/ventura", neogov_page(0))])
    assert Neogov().fetch("ventura") == []

    def home(url, **kw):
        r = html("<html>home</html>")
        r.url = "https://www.governmentjobs.com"
        return r

    monkeypatch.setattr(http, "get", home)
    with pytest.raises(BoardGone):
        Neogov().fetch("nope")
    routes(monkeypatch, [("/careers/ventura", html("<html>x</html>"))])
    with pytest.raises(SoftBlocked):
        Neogov().fetch("ventura")


ODOO_LIST = """<html><head><meta name="generator" content="Odoo"/></head><body>
<div class="row pb16"><div id="jobs_grid"><div class="row flex-column">
<div class="col-lg mb32"><div class="card">
 <a draggable="false" href="/jobs/odoo-implementer-1"
  class="text-decoration-none">
  <div class="card-body"><h3>Odoo Implementer</h3>
  <h5><span>2</span> open positions</h5>
  <address class="o_portal_address mb-0"><div itemscope="itemscope">
   <span itemprop="streetAddress">52 Gamal, Cairo, Egypt</span></div></address>
 </div></a></div></div>
<div class="col-lg mb32"><div class="card">
 <a href="/jobs/detail/functional-consultant-3"><div>
 <h3>Functional Consultant</h3></div></a>
</div></div></div></div>
<a href="/jobs/page/2">2</a><a href="/jobs/page/2">Next</a>
</body></html>"""

ODOO_LIST_2 = """<html>Odoo<a href="/jobs/sales-rep-9"><h3>Sales Rep</h3></a>
<a href="/jobs/page/2">2</a><a href="/jobs/odoo-implementer-1"><h3>Dup</h3></a>
</html>"""

ODOO_JOB = """<html><div id="wrap" class="js_hr_recruitment">
<div itemscope="itemscope" itemtype="https://schema.org/JobPosting">
<meta itemprop="datePosted" content="2026-04-09"/>
<meta itemprop="title" content="Odoo Implementer"/>
<span itemprop="hiringOrganization" itemscope="itemscope"
 itemtype="https://schema.org/Organization">
<meta itemprop="name" content="GK SMART  TECHNOLOGIES"/></span>
<section class="pb32"><h1>Odoo Implementer</h1><address>
<span itemprop="addressLocality">Nasr City</span>,
<span itemprop="addressCountry">Egypt</span></address></section>
<div><section class="pt32"><div class="row">
<div class="col-lg-8" itemprop="description">
<p class="lead">Implement <b>Odoo</b></p>
<div><ul><li>Test</li></ul></div></div></div></section></div>
</div></div></html>"""

ODOO_JOB_PLAIN = """<html><div itemscope="itemscope" itemtype="https://schema.org/JobPosting">
<meta itemprop="datePosted" content="2026-06-22"/>
<section class="pb32"><h1>Functional Consultant</h1></section>
<div><section class="s_text_block"><div class="container">
<h3>Overview:</h3><p>We seek a consultant.</p></div></section></div>
</div></html>"""


def test_odoo(monkeypatch):
    routes(
        monkeypatch,
        [
            ("/jobs/odoo-implementer-1", html(ODOO_JOB)),
            ("/jobs/detail/functional-consultant-3", html(ODOO_JOB_PLAIN)),
            ("/jobs/sales-rep-9", not_found()),
            ("/jobs/page/2", html(ODOO_LIST_2)),
            ("gkist-eg.odoo.com/jobs", html(ODOO_LIST)),
        ],
    )
    a, b, c = Odoo().fetch("gkist-eg")
    assert a.url == "https://gkist-eg.odoo.com/jobs/odoo-implementer-1"
    assert (
        a.title == "Odoo Implementer" and a.company == "GK SMART TECHNOLOGIES"
    )
    assert a.location == "Nasr City, Egypt" and a.posted_at == "2026-04-09"
    assert "Implement" in a.description and "Test" in a.description
    assert b.url.endswith("/jobs/detail/functional-consultant-3")
    assert b.title == "Functional Consultant"
    assert "We seek a consultant." in b.description
    assert c.url.endswith("/jobs/sales-rep-9") and c.title == "Sales Rep"


def test_odoo_empty_gone_and_blocked(monkeypatch):
    routes(
        monkeypatch,
        [("gkist-eg.odoo.com/jobs", html("<html>Odoo: no jobs</html>"))],
    )
    assert Odoo().fetch("gkist-eg") == []
    routes(monkeypatch, [("nope.odoo.com/jobs", not_found())])
    with pytest.raises(BoardGone):
        Odoo().fetch("nope")

    def away(url, **kw):
        r = html("<html>Odoo signup</html>")
        r.url = "https://www.odoo.com/trial"
        return r

    monkeypatch.setattr(http, "get", away)
    with pytest.raises(BoardGone):
        Odoo().fetch("nope")
    routes(monkeypatch, [("x.odoo.com/jobs", html("<html>blocked</html>"))])
    with pytest.raises(SoftBlocked):
        Odoo().fetch("x")


def flight(jobs, total_pages=1, total=None):
    data = {
        "data": jobs,
        "errors": [],
        "meta": {
            "totalItems": total or len(jobs),
            "currentPage": 1,
            "itemsPerPage": 10,
            "totalPages": total_pages,
        },
    }
    chunk = '5:["$","$L14",null,{"locale":"de","jobsData":%s,"x":1}]\n' % (
        json.dumps(data, ensure_ascii=False)
    )
    # the stream carries the data as the body of a JS string
    return html(
        "<html><head><title>DSW21</title></head><body><script>"
        f"self.__next_f.push([1,{json.dumps(chunk)}])</script></body></html>"
    )


def onlyfy_job(n, title, **kw):
    return {
        "id": n,
        "title": title,
        "cityName": "Dortmund",
        "publishedAt": "2026-12-09T05:38:33+01:00",
        "jobAdUrl": f"https://dsw21.onlyfy.jobs/job/{n}abc",
        "areApplicationsStopped": False,
        **kw,
    }


def test_onlyfy(monkeypatch):
    posting = ld(
        title="Busfahrer",
        description="<p>Fahren</p>",
        datePosted="2026-12-09",
        hiringOrganization={"@type": "Organization", "name": "DSW21"},
    )
    routes(
        monkeypatch,
        [
            ("/job/2abc", html(posting)),
            ("en?page=2", flight([onlyfy_job(3, "Tram")], 2)),
            (
                "/en",
                flight(
                    [
                        onlyfy_job(1, "Stadtbahn"),
                        onlyfy_job(2, "Busfahrer*in "),
                        onlyfy_job(9, "Stopped", areApplicationsStopped=True),
                    ],
                    2,
                    4,
                ),
            ),
        ],
    )
    a, b, c = Onlyfy().fetch("dsw21")
    assert [x.title for x in (a, b, c)] == ["Stadtbahn", "Busfahrer", "Tram"]
    assert a.url == "https://dsw21.onlyfy.jobs/job/1abc"
    assert a.company == "DSW21" and a.location == "Dortmund"
    assert b.description == "Fahren" and b.posted_at == "2026-12-09"


def test_onlyfy_empty_gone_and_blocked(monkeypatch):
    routes(monkeypatch, [("/en", flight([], 1, 0))])
    assert Onlyfy().fetch("dsw21") == []
    routes(monkeypatch, [("/en", not_found())])
    with pytest.raises(BoardGone):
        Onlyfy().fetch("dsw21")
    routes(monkeypatch, [("/en", html("<html>nothing</html>"))])
    with pytest.raises(SoftBlocked):
        Onlyfy().fetch("dsw21")


def test_jobylon_js_strings():
    from jobmcp.vendors.jobylon import unjs

    assert unjs(r"Chef \u0026 Co \'x\' \\ \x41") == "Chef & Co 'x' \\ A"
