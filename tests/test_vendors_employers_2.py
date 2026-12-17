"""Single-employer career sites (Meituan, Tencent, TikTok, Garena, Bolt):
the classes are tested directly, with fixtures shaped like the live answers."""

import json

import pytest

from jobmcp import http
from jobmcp.vendors import base
from jobmcp.vendors.bolt import Bolt, parse_jobs
from jobmcp.vendors.garena import Garena
from jobmcp.vendors.meituan import Meituan
from jobmcp.vendors.tencent import Tencent
from jobmcp.vendors.tiktok import TikTok


class FakeResp:
    def __init__(self, data=None, text="", status=200):
        self._d, self.text, self.status_code = data, text, status
        self.headers = {}

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise http.requests.HTTPError(str(self.status_code))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    for mod in ("meituan", "tencent", "tiktok", "garena", "bolt"):
        m = __import__(f"jobmcp.vendors.{mod}", fromlist=["GATE"])
        monkeypatch.setattr(m.GATE, "min_interval", 0.0)


CASES = [
    (
        Meituan,
        "meituan",
        ["https://zhaopin.meituan.com/web/position/detail?jobUnionId=4697"],
        [
            "https://zhaopin.meituan.com/web/position",
            "https://zhaopin.meituan.com/web/position/detail",
            "https://www.meituan.com/web/position/detail?jobUnionId=4697",
        ],
    ),
    (
        Tencent,
        "tencent",
        [
            "https://careers.tencent.com/en-us/jobdesc.html?postId=2098314",
            "https://careers.tencent.com/jobdesc.html?postId=2098314",
        ],
        [
            "https://careers.tencent.com/en-us/search.html",
            "https://careers.tencent.com/jobdesc.html",
            "https://www.tencent.com/jobdesc.html?postId=2098314",
        ],
    ),
    (
        TikTok,
        "tiktok",
        [
            "https://lifeattiktok.com/search/7716788437147207989",
            "https://lifeattiktok.com/position/7716788437147207989/detail",
        ],
        [
            "https://lifeattiktok.com/search",
            "https://lifeattiktok.com/about",
            "https://www.tiktok.com/search/7716788437147207989",
        ],
    ),
    (
        Garena,
        "garena",
        [
            "https://careers.garena.com/global/careers/J02145119",
            "https://careers.garena.com/sg/careers/J02145119?x=1",
        ],
        [
            "https://careers.garena.com/global/careers",
            "https://careers.garena.com/global/about",
            "https://garena.com/careers/J02145119",
        ],
    ),
    (
        Bolt,
        "bolt",
        [
            "https://bolt.eu/en/careers/positions/"
            "2e9d5bb0-fd08-419a-9c04-dcb88f6a3355/",
            "https://bolt.eu/de/careers/positions/"
            "2e9d5bb0-fd08-419a-9c04-dcb88f6a3355/?tab=apply",
        ],
        [
            "https://bolt.eu/en/careers/positions/",
            "https://bolt.eu/en/careers/",
            "https://bolt.eu/en/cities/tallinn/",
            "https://example.com/en/careers/positions/"
            "2e9d5bb0-fd08-419a-9c04-dcb88f6a3355/",
        ],
    ),
]


@pytest.mark.parametrize("cls,key,good,bad", CASES)
def test_urls_and_board_name(cls, key, good, bad):
    v = cls()
    for u in good:
        assert v.board_from_url(u) == key
    for u in bad:
        assert v.board_from_url(u) is None
    assert v.normalize_board(f" {key.upper()}/ ") == key
    with pytest.raises(ValueError):
        v.normalize_board("somebody-else")


# Meituan -----------------------------------------------------------------


def _mt_row(i, status="000", cities=("北京市", "上海市")):
    return {
        "jobUnionId": str(4697000000 + i),
        "name": f"后端开发工程师 {i}",
        "jobStatus": status,
        "cityList": [
            {"code": None, "name": c, "children": None} for c in cities
        ],
        "jobDuty": "岗位职责\n1. 开发",
        "jobRequirement": "岗位要求\n1. 本科",
        "highLight": None,
        "refreshTime": 1786960999000,
    }


def _mt_page(rows, page, total_page, total):
    return FakeResp(
        {
            "data": {
                "list": rows,
                "page": {
                    "pageNo": page,
                    "pageSize": 50,
                    "totalPage": total_page,
                    "totalCount": total,
                },
            },
            "status": 1,
            "message": "成功",
        }
    )


def test_meituan_pages_and_parses(monkeypatch):
    calls = []

    def post(url, **kw):
        calls.append(kw["json"]["page"]["pageNo"])
        n = kw["json"]["page"]["pageNo"]
        if n == 1:
            rows = [_mt_row(i) for i in range(50)]
            rows[3] = _mt_row(3, status="999")  # closed
            rows[4] = _mt_row(0)  # a duplicate
            return _mt_page(rows, 1, 2, 53)
        return _mt_page(
            [_mt_row(100 + i, cities=()) for i in range(3)], 2, 2, 53
        )

    monkeypatch.setattr(http, "post", post)
    jobs = Meituan().fetch("meituan")
    assert calls == [1, 2]
    assert len(jobs) == 48 + 3
    j = jobs[0]
    assert j.url == (
        "https://zhaopin.meituan.com/web/position/detail?jobUnionId=4697000000"
    )
    assert j.company == "Meituan" and j.location == "北京市 / 上海市"
    assert j.description.startswith("岗位职责") and "岗位要求" in j.description
    assert jobs[-1].location == ""


def test_meituan_empty_or_odd_answers_are_soft_blocks(monkeypatch):
    for resp in (
        _mt_page([], 1, 0, 0),
        FakeResp({"status": 0, "message": "busy"}),
        FakeResp({"data": None, "status": 1}),
        _mt_page([_mt_row(1, status="999")], 1, 1, 1),
    ):
        monkeypatch.setattr(http, "post", lambda *a, r=resp, **k: r)
        with pytest.raises(base.SoftBlocked):
            Meituan().fetch("meituan")


# Tencent -----------------------------------------------------------------


def _tc_post(i, valid=True):
    return {
        "Id": 0,
        "PostId": str(2098314000 + i),
        "RecruitPostName": f"Engineer {i}",
        "CountryName": "China",
        "LocationName": "Shenzhen",
        "Responsibility": "1. Build\r\n2. Ship",
        "LastUpdateTime": "December 13,2026",
        "IsValid": valid,
    }


def test_tencent_pages_and_parses(monkeypatch):
    seen = []

    def get(url, **kw):
        n = kw["params"]["pageIndex"]
        seen.append((n, kw["params"]["pageSize"]))
        if n == 1:
            posts = [_tc_post(i) for i in range(100)]
            posts[5] = _tc_post(5, valid=False)
        else:
            posts = [_tc_post(200 + i) for i in range(2)]
        return FakeResp({"Code": 200, "Data": {"Count": 102, "Posts": posts}})

    monkeypatch.setattr(http, "get", get)
    jobs = Tencent().fetch("tencent")
    assert seen == [(1, 100), (2, 100)]
    assert len(jobs) == 99 + 2
    j = jobs[0]
    assert (
        j.url
        == "https://careers.tencent.com/en-us/jobdesc.html?postId=2098314000"
    )
    assert j.location == "Shenzhen, China" and j.company == "Tencent"
    assert j.description == "1. Build\r\n2. Ship"


def test_tencent_empty_or_odd_answers_are_soft_blocks(monkeypatch):
    for resp in (
        FakeResp({"Code": 200, "Data": {"Count": 0, "Posts": []}}),
        FakeResp({"Code": 500, "Data": None}),
        FakeResp(
            {"Code": 200, "Data": {"Count": 1, "Posts": [_tc_post(1, False)]}}
        ),
    ):
        monkeypatch.setattr(http, "get", lambda *a, r=resp, **k: r)
        with pytest.raises(base.SoftBlocked):
            Tencent().fetch("tencent")


# TikTok ------------------------------------------------------------------


def _tt_post(i, city="New York"):
    return {
        "id": str(7716788437147207000 + i),
        "code": f"A{i}",
        "title": f"Project Intern {i}",
        "description": "Grow the business.",
        "requirement": "Minimum Qualification(s):\n- Pursuing a degree",
        "city_info": {
            "code": "CT_114",
            "en_name": city,
            "name": None,
            "parent": {
                "en_name": "New York",
                "parent": {"en_name": "United States of America"},
            },
        },
        "job_post_info": {"min_salary": None},
    }


def test_tiktok_pages_and_parses(monkeypatch):
    calls = []

    def post(url, **kw):
        calls.append((kw["json"]["offset"], kw["headers"]))
        off = kw["json"]["offset"]
        n = 100 if off == 0 else 20
        posts = [_tt_post(off + i) for i in range(n)]
        return FakeResp(
            {"code": 0, "data": {"job_post_list": posts, "count": 120}}
        )

    monkeypatch.setattr(http, "post", post)
    jobs = TikTok().fetch("tiktok")
    assert [c[0] for c in calls] == [0, 100]
    assert calls[0][1] == {"website-path": "tiktok"}
    assert len(jobs) == 120
    j = jobs[0]
    assert j.url == "https://lifeattiktok.com/search/7716788437147207000"
    assert j.location == "New York, United States of America"
    assert j.company == "TikTok" and "Pursuing a degree" in j.description
    assert j.description.startswith("Grow the business.")


def test_tiktok_empty_or_odd_answers_are_soft_blocks(monkeypatch):
    for resp in (
        FakeResp({"code": 0, "data": {"job_post_list": [], "count": 0}}),
        FakeResp({"code": 0, "data": {"job_post_list": None}}),
        FakeResp({"code": 10001, "data": None, "message": "denied"}),
    ):
        monkeypatch.setattr(http, "post", lambda *a, r=resp, **k: r)
        with pytest.raises(base.SoftBlocked):
            TikTok().fetch("tiktok")


# Garena ------------------------------------------------------------------


def _g_job(i, place="Singapore", desc=""):
    return {
        "id": f"J0214{i:04d}",
        "title": f"AI Engineer {i}",
        "tags": {
            "location": [place, place],
            "job_category": ["Engineering and Technology"],
            "job_type": ["Experienced (Individual Contributor)"],
        },
        "description": desc,
    }


def test_garena_lists_then_reads_each_posting(monkeypatch):
    seen = []

    def post(url, **kw):
        seen.append((url, kw["params"]))
        return FakeResp(
            {
                "filters": {},
                "jobs": [_g_job(1), _g_job(2, "Manila"), _g_job(1)],
            }
        )

    def get(url, **kw):
        seen.append((url, kw["params"]))
        if url.endswith("J02140002"):
            return FakeResp(status=500)
        return FakeResp(
            {
                "job": {
                    "id": "J02140001",
                    "job_description": "<ul><li>Build agents</li></ul>",
                    "job_requirements": "<p>Python</p>",
                    "related_jobs": [],
                }
            }
        )

    monkeypatch.setattr(http, "post", post)
    monkeypatch.setattr(http, "get", get)
    jobs = Garena().fetch("garena")
    assert len(jobs) == 2
    a, b = jobs
    assert a.url == "https://careers.garena.com/global/careers/J02140001"
    assert a.location == "Singapore" and a.company == "Garena"
    assert "Build agents" in a.description and "Python" in a.description
    assert b.location == "Manila" and b.description == ""
    assert seen[0] == (
        "https://careers.garena.com/api/job/list",
        {"office": "global"},
    )
    assert seen[1][0].endswith("/api/job/detail/J02140001")


def test_garena_does_not_refetch_postings_it_has_read(monkeypatch):
    old = Garena().fetch.__self__  # the vendor, only for its name
    from jobmcp.models import Job

    url = "https://careers.garena.com/global/careers/J02140001"
    prev = {
        url: Job(
            "garena", "garena", "AI Engineer 1", "Garena", "", url, "", "Text"
        )
    }
    monkeypatch.setattr(
        http, "post", lambda *a, **k: FakeResp({"jobs": [_g_job(1)]})
    )

    def get(*a, **k):
        raise AssertionError("no detail fetch expected")

    monkeypatch.setattr(http, "get", get)
    [j] = old.fetch("garena", previous=prev)
    assert j.description == "Text"


def test_garena_detail_fetches_are_capped(monkeypatch):
    from jobmcp.vendors import garena

    monkeypatch.setattr(garena, "DETAIL_PER_RUN", 3)
    n = {"get": 0}

    def get(url, **kw):
        n["get"] += 1
        return FakeResp({"job": {"job_description": "<p>x</p>"}})

    monkeypatch.setattr(
        http,
        "post",
        lambda *a, **k: FakeResp({"jobs": [_g_job(i) for i in range(10)]}),
    )
    monkeypatch.setattr(http, "get", get)
    jobs = Garena().fetch("garena")
    assert len(jobs) == 10 and n["get"] == 3


def test_garena_empty_or_odd_answers_are_soft_blocks(monkeypatch):
    for resp in (
        FakeResp({"jobs": []}),
        FakeResp({"error": "ERROR__BAD_REQUEST"}),
    ):
        monkeypatch.setattr(http, "post", lambda *a, r=resp, **k: r)
        with pytest.raises(base.SoftBlocked):
            Garena().fetch("garena")


# Bolt --------------------------------------------------------------------


def _bolt_job(pid, title, locs, posted="$D2026-11-24T00:00:00.000Z"):
    return {
        "id": pid,
        "header": {
            "roleTitle": title,
            "parentTeamTitle": "Sales & Account Management",
            "locations": locs,
        },
        "body": {
            "description": f"{title} at Bolt.",
            "jobPostedDate": posted,
            "applyLinkProps": {
                "size": "3",
                "href": f"/en/careers/positions/{pid}/",
                "linkComponent": "$22",
            },
        },
    }


def _bolt_page(jobs, split=3000):
    """A page whose flight stream cuts the array in the middle, as Next.js
    does, with the pieces escaped inside separate push() calls."""
    flight = (
        'd:["$","article",null,{"children":[["$","$L21",null,'
        '{"parsedJobs":' + json.dumps(jobs) + ',"other":1}]]}]\n'
    )
    pieces = [flight[i : i + split] for i in range(0, len(flight), split)]
    pushes = "".join(
        f"<script>self.__next_f.push([1,{json.dumps(p)}])</script>"
        for p in pieces
    )
    return (
        "<html><body><script>self.__next_f.push([0])</script>"
        + pushes
        + "</body></html>"
    )


EE = [{"city": "Tallinn", "country": "Estonia", "countryCode": "ee"}]
RO = [{"city": "Bucharest", "country": "Romania", "countryCode": "ro"}]


def test_bolt_parses_the_flight_stream(monkeypatch):
    page = _bolt_page(
        [
            _bolt_job(
                "2e9d5bb0-fd08-419a-9c04-dcb88f6a3355", "Account Manager", EE
            ),
            _bolt_job(
                "457b5f55-4d54-43d0-92a6-b809f305f3f7",
                "Courier é Lead",
                EE + RO + EE,
            ),
            _bolt_job("2e9d5bb0-fd08-419a-9c04-dcb88f6a3355", "Duplicate", EE),
            _bolt_job("ffffffff-fd08-419a-9c04-dcb88f6a3355", "", EE),
        ],
        split=300,
    )
    calls = []

    def get(url, **kw):
        calls.append(url)
        return FakeResp(text=page)

    monkeypatch.setattr(http, "get", get)
    jobs = Bolt().fetch("bolt")
    assert calls == ["https://bolt.eu/en/careers/positions/"]
    assert [j.title for j in jobs] == ["Account Manager", "Courier é Lead"]
    a, b = jobs
    assert a.url == (
        "https://bolt.eu/en/careers/positions/"
        "2e9d5bb0-fd08-419a-9c04-dcb88f6a3355/"
    )
    assert a.company == "Bolt" and a.location == "Tallinn, Estonia"
    assert a.posted_at == "2026-11-24T00:00:00.000Z"
    assert a.description == "Account Manager at Bolt."
    assert b.location == "Tallinn, Estonia / Bucharest, Romania"
    assert len(parse_jobs(page)) == 4


def test_bolt_empty_or_changed_pages_are_soft_blocks(monkeypatch):
    for text in (
        _bolt_page([]),
        "<html>nothing</html>",
        "<html>Just a moment...</html>",
    ):
        monkeypatch.setattr(
            http, "get", lambda *a, t=text, **k: FakeResp(text=t)
        )
        with pytest.raises(base.SoftBlocked):
            Bolt().fetch("bolt")
    monkeypatch.setattr(http, "get", lambda *a, **k: FakeResp(status=404))
    with pytest.raises(base.BoardGone):
        Bolt().fetch("bolt")
    assert parse_jobs("") is None
