"""Single-employer vendors (Amazon, Apple, Atlassian, Goldman Sachs, IBM,
EPAM, Dassault Systemes): fixtures shaped like the live responses, tested on
the classes directly."""

from __future__ import annotations

import gzip
import json

import pytest

from jobmcp import http
from jobmcp.models import Job
from jobmcp.vendors import amazon, apple, atlassian, dassault, epam
from jobmcp.vendors import goldmansachs, ibm
from jobmcp.vendors.base import SoftBlocked


class Resp:
    def __init__(self, data=None, text="", content=None, status=200):
        self._d, self.status_code = data, status
        self.text = text
        self.content = content if content is not None else text.encode()
        self.headers = {}

    def json(self):
        return self._d

    def raise_for_status(self):
        pass


def _all_classes():
    return [
        (amazon.Amazon(), "amazon"),
        (apple.Apple(), "apple"),
        (atlassian.Atlassian(), "atlassian"),
        (goldmansachs.GoldmanSachs(), "goldmansachs"),
        (ibm.IBM(), "ibm"),
        (epam.Epam(), "epam"),
        (dassault.Dassault(), "dassault"),
    ]


@pytest.mark.parametrize("v,key", _all_classes())
def test_one_board_key(v, key):
    assert v.normalize_board(key.upper() + "/") == key
    with pytest.raises(ValueError):
        v.normalize_board("somebody-else")
    with pytest.raises(ValueError):
        v.normalize_board("")


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.amazon.jobs/en/jobs/10627528/process-assistant", True),
        ("https://amazon.jobs/en/jobs/10627528", True),
        ("https://www.amazon.jobs/en/search?base_query=sde", False),
        ("https://www.amazon.com/jobs/10627528", False),
        ("https://jobs.apple.com/en-us/details/114438158/us-specialist", True),
        (
            "https://jobs.apple.com/en-us/details/200699432-3956/x?team=SFTWR",
            True,
        ),
        (
            "https://jobs.apple.com/en-us/search?location=united-states-USA",
            False,
        ),
        ("https://apple.com/careers/details/114438158", False),
    ],
)
def test_url_classification_amazon_apple(url, expected):
    got = [
        v.board_from_url(url)
        for v in (amazon.Amazon(), apple.Apple())
        if v.board_from_url(url)
    ]
    assert bool(got) is expected
    if expected:
        assert got[0] in ("amazon", "apple")


@pytest.mark.parametrize(
    "vendor,url,expected",
    [
        (
            atlassian.Atlassian(),
            "https://www.atlassian.com/company/careers/details/30738",
            "atlassian",
        ),
        (
            atlassian.Atlassian(),
            "https://www.atlassian.com/company/careers/all-jobs",
            None,
        ),
        (
            atlassian.Atlassian(),
            "https://www.atlassian.com/software/jira/pricing",
            None,
        ),
        (
            goldmansachs.GoldmanSachs(),
            "https://higher.gs.com/roles/180186",
            "goldmansachs",
        ),
        (goldmansachs.GoldmanSachs(), "https://higher.gs.com/results", None),
        (goldmansachs.GoldmanSachs(), "https://www.gs.com/roles/12", None),
        (
            ibm.IBM(),
            "https://careers.ibm.com/careers/JobDetail?jobId=145895",
            "ibm",
        ),
        (ibm.IBM(), "https://careers.ibm.com/careers/SearchJobs", None),
        (ibm.IBM(), "https://www.ibm.com/careers/JobDetail?jobId=1", None),
        (
            epam.Epam(),
            "https://careers.epam.com/en/vacancy/azure-systems-architect-"
            "bltvlilukghf6am645z_en",
            "epam",
        ),
        (epam.Epam(), "https://careers.epam.com/en/jobs", None),
        (epam.Epam(), "https://www.epam.com/en/vacancy/x-bltabc_en", None),
        (
            dassault.Dassault(),
            "https://www.3ds.com/careers/jobs/system-storage-engineer-551341",
            "dassault",
        ),
        (dassault.Dassault(), "https://www.3ds.com/careers/jobs", None),
        (dassault.Dassault(), "https://www.3ds.com/products", None),
    ],
)
def test_url_classification_the_rest(vendor, url, expected):
    assert vendor.board_from_url(url) == expected


# Amazon ---------------------------------------------------------------


def _amz(i, country="USA", city="Salinas"):
    return {
        "id": f"uuid-{i}",
        "id_icims": str(10000000 + i),
        "title": f"Role {i}",
        "company_name": "Amazon.com Services LLC",
        "description": "Build<br/><br/>things",
        "basic_qualifications": "- 1+ years<br/>- Degree",
        "preferred_qualifications": "- Mentoring",
        "job_path": f"/en/jobs/{10000000 + i}/role-{i}",
        "location": f"{country}, CA, {city}",
        "normalized_location": f"{city}, California, {country}",
        "posted_date": "December 13, 2026",
        "locations": ['{"type":"ONSITE"}'],
    }


def _amz_get(counts, usa_split, pages):
    def get(url, **kw):
        p = kw["params"]
        pages.append(dict(p))
        if p.get("facets[]") == "normalized_country_code":
            facet = [{c: n} for c, n in counts.items()]
            return Resp(
                {
                    "error": None,
                    "hits": sum(counts.values()),
                    "facets": {"normalized_country_code_facet": facet},
                    "jobs": [_amz(0)],
                }
            )
        if p.get("facets[]") == "business_category":
            facet = [{c: n} for c, n in usa_split.items()]
            return Resp(
                {
                    "error": None,
                    "hits": 10000,
                    "facets": {"business_category_facet": facet},
                    "jobs": [_amz(0)],
                }
            )
        country = p["normalized_country_code[]"]
        cat = p.get("business_category[]", "")
        n = usa_split[cat] if cat else counts[country]
        n = min(n, 10000)
        off, lim = p["offset"], p["result_limit"]
        base = sum(map(ord, country + cat)) * 1000
        rows = [_amz(base + i, country) for i in range(off, min(off + lim, n))]
        return Resp({"error": None, "hits": n, "jobs": rows})

    return get


def test_amazon_reads_country_by_country_and_pages_by_hundred(monkeypatch):
    pages = []
    monkeypatch.setattr(
        http, "get", _amz_get({"IND": 150, "JPN": 30}, {}, pages)
    )
    jobs = amazon.Amazon().fetch("amazon")
    assert len(jobs) == 180
    j = jobs[0]
    assert j.url.startswith("https://www.amazon.jobs/en/jobs/")
    assert j.company == "Amazon" and j.posted_at == "2026-12-13"
    assert j.location.endswith("IND") and "Salinas" in j.location
    assert "Build" in j.description and "Basic qualifications" in j.description
    data = [p for p in pages if "offset" in p]
    assert [(p["normalized_country_code[]"], p["offset"]) for p in data] == [
        ("IND", 0),
        ("IND", 100),
        ("JPN", 0),
    ]
    assert all(p["result_limit"] == 100 for p in data)
    assert len({x.url for x in jobs}) == 180


def test_amazon_splits_a_country_over_the_window_by_category(monkeypatch):
    pages = []
    monkeypatch.setattr(
        http,
        "get",
        _amz_get({"USA": 12691}, {"aws": 120, "retail": 40}, pages),
    )
    monkeypatch.setattr(amazon, "MAX_PAGES", 5)
    jobs = amazon.Amazon().fetch("amazon")
    cats = {p.get("business_category[]") for p in pages if "offset" in p}
    assert cats == {"aws", "retail"}
    assert len(jobs) == 160


def test_amazon_caps_the_pages_per_run(monkeypatch):
    pages = []
    monkeypatch.setattr(http, "get", _amz_get({"IND": 5000}, {}, pages))
    monkeypatch.setattr(amazon, "MAX_PAGES", 3)
    # a partial list would close the postings not reached: fail instead
    with pytest.raises(SoftBlocked):
        amazon.Amazon().fetch("amazon")
    assert len([p for p in pages if "offset" in p]) == 3


def test_amazon_refuses_empty_and_error_answers(monkeypatch):
    monkeypatch.setattr(
        http,
        "get",
        lambda url, **kw: Resp(
            {"error": None, "hits": 0, "facets": {}, "jobs": []}
        ),
    )
    with pytest.raises(SoftBlocked):
        amazon.Amazon().fetch("amazon")
    monkeypatch.setattr(
        http,
        "get",
        lambda url, **kw: Resp(
            {"error": "Cannot return more than 10000 results", "jobs": None}
        ),
    )
    with pytest.raises(SoftBlocked):
        amazon.Amazon().fetch("amazon")


# Apple ----------------------------------------------------------------


def _apple_row(i, home=False):
    return {
        "id": f"PIPE-{i}",
        "jobSummary": "Apple Retail is where<br>the best comes together.",
        "locations": [
            {
                "city": "Cupertino",
                "stateProvince": "California",
                "countryName": "United States of America",
                "name": "Cupertino",
                "level": 3,
            }
        ],
        "positionId": str(114438000 + i),
        "postingTitle": f"Engineer {i}",
        "transformedPostingTitle": f"engineer-{i}",
        "postDateInGMT": "2026-12-13T17:43:22.489190398Z",
        "homeOffice": home,
        "postExternal": True,
        "team": {"teamName": "Software", "teamCode": "SFTWR"},
    }


def _apple_page(rows, total):
    data = {
        "loaderData": {
            "root": {"locale": "en-us"},
            "search": {
                "searchResults": rows,
                "totalRecords": total,
                "page": "1",
            },
        }
    }
    literal = json.dumps(json.dumps(data))  # a JS string literal of JSON
    return (
        "<html><script>window.__staticRouterHydrationData = "
        f"JSON.parse({literal});</script></html>"
    )


def test_apple_reads_the_hydration_blob_page_by_page(monkeypatch):
    seen = []
    total = 25
    rows = [_apple_row(i) for i in range(total)]
    rows[0]["jobSummary"] = 'He said "hi"); then left'  # quotes in the text

    def get(url, **kw):
        page = kw["params"]["page"]
        seen.append(page)
        chunk = rows[(page - 1) * 20 : page * 20]
        return Resp(text=_apple_page(chunk, total))

    monkeypatch.setattr(http, "get", get)
    jobs = apple.Apple().fetch("apple")
    assert seen == [1, 2] and len(jobs) == 25
    j = jobs[0]
    assert j.url == (
        "https://jobs.apple.com/en-us/details/114438000/engineer-0"
    )
    assert j.title == "Engineer 0" and j.company == "Apple"
    assert j.location == "Cupertino, California, United States of America"
    assert j.posted_at.startswith("2026-12-13")
    assert j.description == 'He said "hi"); then left'
    assert apple.Apple().board_from_url(j.url) == "apple"


def test_apple_marks_remote_and_skips_unpublished():
    row = _apple_row(1, home=True)
    assert apple.to_job("apple", "apple", row).location.startswith("Remote ")
    row["postExternal"] = False
    assert apple.to_job("apple", "apple", row) is None


def test_apple_refuses_pages_without_results(monkeypatch):
    monkeypatch.setattr(
        http, "get", lambda url, **kw: Resp(text="<html>Access Denied</html>")
    )
    with pytest.raises(SoftBlocked):
        apple.Apple().fetch("apple")
    monkeypatch.setattr(
        http, "get", lambda url, **kw: Resp(text=_apple_page([], 0))
    )
    with pytest.raises(SoftBlocked):
        apple.Apple().fetch("apple")


# Atlassian ------------------------------------------------------------


def _atl(i, locations=None):
    return {
        "portalJobPost": {
            "portalId": 242,
            "portalUrl": f"https://careers-apac-atlassian.icims.com/jobs/{i}/x/job",
            "id": i,
            "updatedDate": "2026-12-10 02:09 AM",
        },
        "id": i,
        "portalId": 242,
        "title": f"Account Associate {i}",
        "locations": locations
        or [
            "Manila - Philippines -   Manila,  1634 Philippines",
            "Remote - Remote",
        ],
        "category": "Sales",
        "overview": "<p><strong>Working at Atlassian</strong></p>",
        "responsibilities": "<p>Lead renewals</p>",
        "qualifications": "<ul><li>Sales</li></ul>",
        "applyUrl": "https://careers-apac-atlassian.icims.com/jobs/1/x/job",
    }


def test_atlassian_one_request_lists_everything(monkeypatch):
    calls = []

    def get(url, **kw):
        calls.append(url)
        return Resp(
            [
                _atl(30738),
                _atl(30738),
                _atl(
                    30739,
                    [
                        "Remote - India - Remote",
                        "Bengaluru - India -   x,  560071 India",
                    ],
                ),
            ]
        )

    monkeypatch.setattr(http, "get", get)
    jobs = atlassian.Atlassian().fetch("atlassian")
    assert calls == ["https://www.atlassian.com/endpoint/careers/listings"]
    assert [j.url for j in jobs] == [
        "https://www.atlassian.com/company/careers/details/30738",
        "https://www.atlassian.com/company/careers/details/30739",
    ]
    assert jobs[0].location == "Manila, Philippines / Remote"
    assert jobs[1].location == "Remote, India / Bengaluru, India"
    assert jobs[0].company == "Atlassian"
    assert "Working at Atlassian" in jobs[0].description
    assert "Lead renewals" in jobs[0].description


def test_atlassian_refuses_empty_or_odd_answers(monkeypatch):
    for data in ([], {"message": "blocked"}, [{"id": None}]):
        monkeypatch.setattr(http, "get", lambda url, d=data, **kw: Resp(d))
        with pytest.raises(SoftBlocked):
            atlassian.Atlassian().fetch("atlassian")


# Goldman Sachs --------------------------------------------------------


def _gs(i, status="POSTED"):
    return {
        "roleId": f"{180000 + i}_GS_MID_CAREER",
        "jobTitle": f"Analyst {i}",
        "status": status,
        "division": "Asset & Wealth Management",
        "jobFunction": "COO",
        "lastPostedDate": "2026-12-11T21:46:06.316Z",
        "descriptionHtml": "<p><strong>OUR IMPACT</strong></p><p>Text</p>",
        "locations": [
            {
                "city": "London",
                "state": "Greater London, England",
                "country": "United Kingdom",
            }
        ],
    }


def test_goldmansachs_pages_through_graphql(monkeypatch):
    sent = []
    items = [_gs(i) for i in range(60)] + [_gs(99, "CLOSED")]

    def post(url, **kw):
        sent.append((url, kw["json"]))
        q = kw["json"]["variables"]["searchQueryInput"]["page"]
        n, p = q["pageSize"], q["pageNumber"]
        return Resp(
            {
                "data": {
                    "roleSearch": {
                        "totalCount": len(items),
                        "items": items[p * n : (p + 1) * n],
                    }
                }
            }
        )

    monkeypatch.setattr(http, "post", post)
    jobs = goldmansachs.GoldmanSachs().fetch("goldmansachs")
    assert len(jobs) == 60  # the closed one is left out
    assert [
        s[1]["variables"]["searchQueryInput"]["page"]["pageNumber"]
        for s in sent
    ] == [0, 1]
    assert sent[0][0] == "https://api-higher.gs.com/gateway/api/v1/graphql"
    assert sent[0][1]["operationName"] == "GetRoles"
    j = jobs[0]
    assert j.url == "https://higher.gs.com/roles/180000"
    assert j.company == "Goldman Sachs"
    assert j.location == "London, Greater London, England, United Kingdom"
    assert j.description.startswith("OUR IMPACT")
    assert j.posted_at == "2026-12-11T21:46:06.316Z"


def test_goldmansachs_refuses_errors_and_empty(monkeypatch):
    monkeypatch.setattr(
        http,
        "post",
        lambda url, **kw: Resp({"errors": [{"message": "Validation error"}]}),
    )
    with pytest.raises(SoftBlocked):
        goldmansachs.GoldmanSachs().fetch("goldmansachs")
    monkeypatch.setattr(
        http,
        "post",
        lambda url, **kw: Resp(
            {"data": {"roleSearch": {"totalCount": 0, "items": []}}}
        ),
    )
    with pytest.raises(SoftBlocked):
        goldmansachs.GoldmanSachs().fetch("goldmansachs")


# IBM ------------------------------------------------------------------


def _ibm_hit(i, kind="Hybrid"):
    return {
        "_index": "genesis-prod",
        "_id": f"id{i}",
        "_score": None,
        "_source": {
            "url": f"https://careers.ibm.com/careers/JobDetail?jobId={i}",
            "dcdate": "2026-12-13",
            "title": f"Developer {i}",
            "description": "A career in IBM Consulting is built on...",
            "field_keyword_05": "India",
            "field_keyword_17": kind,
            "field_keyword_19": "Bangalore, IN",
        },
        "sort": [1797120000000],
    }


def test_ibm_posts_hundred_at_a_time(monkeypatch):
    sent = []
    hits = [_ibm_hit(i) for i in range(1, 131)]
    hits[3] = _ibm_hit(4, "Remote")

    def post(url, **kw):
        body = kw["json"]
        sent.append((url, body))
        a = body["from"]
        return Resp(
            {
                "took": 5,
                "hits": {
                    "total": {"value": len(hits), "relation": "eq"},
                    "hits": hits[a : a + body["size"]],
                },
            }
        )

    monkeypatch.setattr(http, "post", post)
    jobs = ibm.IBM().fetch("ibm")
    assert len(jobs) == 130
    assert [b["from"] for _, b in sent] == [0, 100]
    assert sent[0][0] == "https://www-api.ibm.com/search/api/v2"
    assert sent[0][1]["size"] == 100 and sent[0][1]["scopes"] == ["careers2"]
    j = jobs[0]
    assert j.url == "https://careers.ibm.com/careers/JobDetail?jobId=1"
    assert j.title == "Developer 1" and j.company == "IBM"
    assert j.location == "Bangalore, IN" and j.posted_at == "2026-12-13"
    assert jobs[3].location == "Remote Bangalore, IN"
    assert ibm.IBM().board_from_url(j.url) == "ibm"


def test_ibm_refuses_errors_and_empty(monkeypatch):
    monkeypatch.setattr(
        http,
        "post",
        lambda url, **kw: Resp(
            {"errors": [{"msg": "Invalid value", "param": "size"}]}
        ),
    )
    with pytest.raises(SoftBlocked):
        ibm.IBM().fetch("ibm")
    monkeypatch.setattr(
        http,
        "post",
        lambda url, **kw: Resp({"hits": {"total": {"value": 0}, "hits": []}}),
    )
    with pytest.raises(SoftBlocked):
        ibm.IBM().fetch("ibm")


# EPAM -----------------------------------------------------------------

EP = "https://careers.epam.com/en/vacancy/"


def _ep_sitemap(*slugs):
    urls = "".join(
        f"<url><loc>{EP}{s}</loc><lastmod>2026-12-13</lastmod></url>"
        for s in slugs
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns='
        '"http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://careers.epam.com/en</loc></url>"
        f"{urls}"
        "<url><loc>https://careers.epam.com/ua/vacancy/x-bltzzz_ua</loc></url>"
        "</urlset>"
    )


def _ep_page(uid, name="Azure Systems Architect", expired=False):
    job = {
        "uid": uid,
        "name": name,
        "city": None,
        "country": [
            {"id": "1", "name": "Latvia"},
            {"id": "2", "name": "Lithuania"},
        ],
        "vacancy_type": "Remote",
        "description": "<p>We are seeking an <strong>architect</strong></p>",
        "category": {
            "responsibilities": [
                "Define the Azure architecture",
                "Drive CI/CD",
            ],
            "requirements": ["8+ years"],
            "technologies": [],
        },
        "created_at": "2026-09-29T08:31:00.600Z",
        "is_expired": expired,
    }
    data = {"props": {"pageProps": {"job": job}}}
    return (
        '<html><script id="__NEXT_DATA__" type="application/json">'
        f"{json.dumps(data)}</script></html>"
    )


def _ep_routes(monkeypatch, sitemap_bytes, pages):
    calls = []

    def get(url, **kw):
        calls.append(url)
        if url.endswith("sitemap.xml.gz"):
            return Resp(content=sitemap_bytes)
        for key, text in pages.items():
            if key in url:
                return Resp(text=text)
        return Resp(text="not found", status=404)

    monkeypatch.setattr(http, "get", get)
    return calls


def test_epam_lists_the_sitemap_and_reads_new_pages(monkeypatch):
    sm = _ep_sitemap(
        "azure-systems-architect-bltaaa111_en",
        "data-engineer-bltbbb222_en",
        "azure-systems-architect-bltaaa111_en",
    )
    calls = _ep_routes(
        monkeypatch,
        gzip.compress(sm.encode()),  # served gzipped, as the real one is
        {
            "bltaaa111": _ep_page("bltaaa111"),
            "bltbbb222": _ep_page("bltbbb222", "Data Engineer"),
        },
    )
    jobs = epam.Epam().fetch("epam")
    assert len(jobs) == 2 and len(calls) == 3  # sitemap + two pages
    j = jobs[0]
    assert j.url == EP + "azure-systems-architect-bltaaa111_en"
    assert j.title == "Azure Systems Architect" and j.company == "EPAM"
    assert j.location == "Remote Latvia / Lithuania"
    assert j.posted_at.startswith("2026-09-29")
    assert "architect" in j.description
    assert "Responsibilities\n- Define the Azure architecture" in j.description
    assert "Technologies" not in j.description
    assert epam.Epam().board_from_url(j.url) == "epam"


def test_epam_caps_page_fetches_and_never_stores_slug_titles(monkeypatch):
    sm = _ep_sitemap("a-bltaaa111_en", "b-bltbbb222_en", "c-bltccc333_en")
    _ep_routes(
        monkeypatch,
        sm.encode(),
        {
            "bltaaa111": _ep_page("bltaaa111", "A"),
            "bltbbb222": _ep_page("bltbbb222", "B"),
            "bltccc333": _ep_page("bltccc333", "C"),
        },
    )
    monkeypatch.setattr(epam, "DETAIL_PER_RUN", 2)
    jobs = epam.Epam().fetch("epam")
    assert [j.title for j in jobs] == ["A", "B"]  # C is read next time


def test_epam_keeps_what_it_has_read(monkeypatch):
    url = EP + "a-bltaaa111_en"
    old = Job("epam", "epam", "Real", "EPAM", "Riga", url, "", "Text")
    _ep_routes(monkeypatch, _ep_sitemap("a-bltaaa111_en").encode(), {})
    [j] = epam.Epam().fetch("epam", previous={url: old})
    assert (j.title, j.location, j.description) == ("Real", "Riga", "Text")


def test_epam_skips_expired_and_foreign_pages():
    assert epam.parse_posting(_ep_page("bltaaa", expired=True), "bltaaa") == {}
    assert epam.parse_posting(_ep_page("bltaaa"), "bltother") == {}
    assert epam.parse_posting("<html>blocked</html>", "bltaaa") == {}


def test_epam_refuses_an_empty_sitemap(monkeypatch):
    _ep_routes(monkeypatch, b"<urlset></urlset>", {})
    with pytest.raises(SoftBlocked):
        epam.Epam().fetch("epam")


# Dassault Systemes ----------------------------------------------------


def _ds_hit(i, title=None):
    slug = f"job-{i}"
    metas = [
        ("url", f"CARD_ID={i}&CONTENT_LANG=en&"),
        ("content_categories_facet", "Cards Language/en"),
        ("card_id", str(i)),
        ("content_title", title or f"Software Engineer {i}"),
        ("content_start_datetime", "2026/12/11 10:12:28"),
        ("content_info_2_value", "India, MH, Pune"),
        (
            "content_summary",
            "<p><strong>Role</strong></p><p>Build &amp; run</p>",
        ),
        ("content_cta_1_url", f"https://www.3ds.com/careers/jobs/{slug}-{i}"),
        ("content_cta_2_url", f"https://talentacquisition.3ds.com/?job={i}"),
        ("meta_cat", "Country/India"),
        ("meta_cat", "City/India, MH, Pune"),
    ]
    return {
        "did": i,
        "url": f"CARD_ID={i}&CONTENT_LANG=en&",
        "metas": [{"name": k, "value": v} for k, v in metas],
    }


def test_dassault_pages_card_search(monkeypatch):
    seen = []
    hits = [_ds_hit(549000 + i) for i in range(130)]

    def get(url, **kw):
        p = kw["params"]
        seen.append((url, p))
        return Resp(
            {
                "nhits": len(hits),
                "start": p["b"],
                "hits": hits[p["b"] : p["b"] + p["hf"]],
            }
        )

    monkeypatch.setattr(http, "get", get)
    jobs = dassault.Dassault().fetch("dassault")
    assert len(jobs) == 130
    assert [p["b"] for _, p in seen] == [0, 100]
    assert seen[0][0] == "https://www.3ds.com/apisearch/card_search_api"
    assert "card_content_type" in seen[0][1]["q"]
    j = jobs[0]
    assert j.url == "https://www.3ds.com/careers/jobs/job-549000-549000"
    assert j.title == "Software Engineer 549000"
    assert j.company == "Dassault Systèmes"
    assert j.location == "India, MH, Pune"
    assert j.posted_at == "2026-12-11T10:12:28"
    assert "Build & run" in j.description
    assert dassault.Dassault().board_from_url(j.url) == "dassault"


def test_dassault_refuses_empty_and_blocked(monkeypatch):
    monkeypatch.setattr(
        http, "get", lambda url, **kw: Resp({"nhits": 0, "hits": []})
    )
    with pytest.raises(SoftBlocked):
        dassault.Dassault().fetch("dassault")
    monkeypatch.setattr(
        http, "get", lambda url, **kw: Resp({"error": "forbidden"})
    )
    with pytest.raises(SoftBlocked):
        dassault.Dassault().fetch("dassault")
