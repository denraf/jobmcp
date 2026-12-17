"""Single-employer career sites: ALDI Nord, BWI, Deutsche Bahn, Heckler &
Koch, Rheinmetall and TKMS. Each class is tested directly, with fixtures
shaped like the live answers."""

import json
from datetime import date, timedelta

import pytest

from jobmcp import http
from jobmcp.vendors import aldi_nord, bwi, deutschebahn
from jobmcp.vendors import heckler_koch, rheinmetall, tkms
from jobmcp.vendors.base import SoftBlocked

from .test_vendors import FakeResp

NEXT_YEAR = (date.today() + timedelta(days=200)).isoformat()
LAST_YEAR = (date.today() - timedelta(days=200)).isoformat()


def page(text: str, status: int = 200) -> FakeResp:
    r = FakeResp(content=text.encode())
    r.status_code = status
    return r


def ld_page(**kw) -> FakeResp:
    data = {"@context": "https://schema.org", "@type": "JobPosting", **kw}
    return page(
        f'<html><script type="application/ld+json">{json.dumps(data)}'
        "</script></html>"
    )


def serve(monkeypatch, handler, posts=None):
    calls = []

    def get(url, **kw):
        calls.append((url, kw))
        return handler(url, kw)

    monkeypatch.setattr(http, "get", get)
    if posts:

        def post(url, **kw):
            calls.append((url, kw))
            return posts(url, kw)

        monkeypatch.setattr(http, "post", post)
    return calls


def check_board(v, ok, bad):
    assert v.normalize_board(ok.upper()) == ok
    assert v.normalize_board(f" {ok}/ ") == ok
    with pytest.raises(ValueError):
        v.normalize_board(bad)


# ALDI Nord ----------------------------------------------------------------


def aldi_row(pid, **kw):
    row = {
        "postingId": str(pid),
        "techId": "Q91FK026203F3VBQB68V4V7GB",
        "title": f"Verkäufer {pid} (m/w/d)",
        "jobCategory": "10421",
        "jobCategoryName": "Verkauf (Filiale)",
        "onlineFrom": "2026-12-10",
        "onlineUntil": NEXT_YEAR,
        "jobTypeName": "Teilzeit",
        "applicationUrl": "https://emea3.recruitmentplatform.com/apply-app/"
        f"pages/application-form?jobId=Q91-{pid}&langCode=de_DE",
        "locations": [
            {
                "zipCode": "25761",
                "city": "Büsum",
                "region": "Schleswig-Holstein",
                "country": "Germany",
                "name": "DENOR027",
            }
        ],
        "slugTitle": f"verkaeufer-{pid}-buesum",
    }
    row.update(kw)
    return row


def aldi_answer(rows, total, page_no=1):
    return {
        "total": total,
        "hasNextPage": len(rows) < total,
        "page": page_no,
        "locale": "de-DE",
        "results": rows,
    }


@pytest.mark.parametrize(
    "url,ok",
    [
        (
            "https://www.aldi-nord.de/karriere/detail/"
            "verkaeufer-in-teilzeit-m-w-d-25-std-buesum-313248.html",
            True,
        ),
        (
            "https://www.aldi.nl/carriere/detail/filiaalmanager-313285.html",
            True,
        ),
        (
            "https://www.aldi.be/jobs/detail/winkelmedewerker-evergem-313112.html",
            True,
        ),
        (
            "https://www.aldi.pt/carreira/detail/colaborador-vila-real-313557.html",
            True,
        ),
        (
            "https://www.aldi.pl/praca/detail/menadzer-katowice-313251.html",
            True,
        ),
        ("https://www.aldi-nord.de/karriere/jobs.html", False),
        ("https://www.aldi-nord.de/karriere/office-jobs/tech.html", False),
        ("https://www.aldi-sued.de/karriere/detail/x-313248.html", False),
        ("https://www.aldi.nl/producten/detail/melk-313285.html", False),
        ("https://example.com/karriere/detail/x-313248.html", False),
    ],
)
def test_aldi_url_classification(url, ok):
    assert aldi_nord.AldiNord().board_from_url(url) == (
        "aldi-nord" if ok else None
    )


def test_aldi_board_key():
    check_board(aldi_nord.AldiNord(), "aldi-nord", "aldi-sued")


def test_aldi_asks_each_country_once_for_the_last_page(monkeypatch):
    def answer(url, kw):
        host = url.split("/")[2]
        body = kw["json"]
        if host != "www.aldi-nord.de":
            return FakeResp(data=aldi_answer([], 0))
        rows = [aldi_row(313000 + i) for i in range(23)]
        n = body["page"] * 10
        return FakeResp(data=aldi_answer(rows[:n], 23, body["page"]))

    calls = serve(monkeypatch, None, posts=answer)
    monkeypatch.setattr(aldi_nord, "DETAIL_PER_RUN", 0)
    jobs = aldi_nord.AldiNord().fetch("aldi-nord")
    pages = [
        kw["json"]["page"]
        for u, kw in calls
        if u.startswith("https://www.aldi-nord.de/")
    ]
    assert pages == [1, 3]  # 23 postings: three pages of ten, asked once
    assert len(jobs) == 23
    j = jobs[0]
    assert j.url == (
        "https://www.aldi-nord.de/karriere/detail/verkaeufer-313000-buesum-"
        "313000.html"
    )
    assert j.location == "Büsum, Schleswig-Holstein, Germany"
    assert j.company == "ALDI Nord" and j.posted_at == "2026-12-10"
    assert {u.split("/")[2] for u, _ in calls} == set(aldi_nord.SITES)


def test_aldi_other_countries_use_their_own_host_and_path(monkeypatch):
    def answer(url, kw):
        if "aldi.nl" in url:
            return FakeResp(data=aldi_answer([aldi_row(313256)], 1))
        return FakeResp(data=aldi_answer([], 0))

    serve(monkeypatch, None, posts=answer)
    monkeypatch.setattr(aldi_nord, "DETAIL_PER_RUN", 0)
    [j] = aldi_nord.AldiNord().fetch("aldi-nord")
    assert (
        j.url
        == "https://www.aldi.nl/carriere/detail/verkaeufer-313256-buesum-313256.html"
    )


def test_aldi_skips_postings_that_are_offline(monkeypatch):
    rows = [
        aldi_row(1, onlineUntil=LAST_YEAR),
        aldi_row(2),
        aldi_row(2),
        aldi_row(3, onlineUntil=None),
    ]

    def answer(url, kw):
        if "aldi-nord.de" in url:
            return FakeResp(data=aldi_answer(rows, 4))
        return FakeResp(data=aldi_answer([], 0))

    serve(monkeypatch, None, posts=answer)
    monkeypatch.setattr(aldi_nord, "DETAIL_PER_RUN", 0)
    jobs = aldi_nord.AldiNord().fetch("aldi-nord")
    assert [j.url.rsplit("-", 1)[1] for j in jobs] == ["2.html", "3.html"]


def test_aldi_reads_the_text_of_new_postings_only(monkeypatch):
    def answer(url, kw):
        rows = [aldi_row(31310), aldi_row(31311)]
        if "aldi-nord.de" in url:
            return FakeResp(data=aldi_answer(rows, 2))
        return FakeResp(data=aldi_answer([], 0))

    def get(url, kw):
        assert url == "https://www.aldi-nord.de/api/job/hr/31310"
        return FakeResp(
            data={
                "jobDutiesLabel": "Aufgaben",
                "jobDuties": "<ul><li>Kasse</li></ul>",
                "jobRequirementsLabel": "Profil",
                "jobRequirements": "<p>Teamgeist</p>",
                "freeText": "",
            }
        )

    serve(monkeypatch, get, posts=answer)
    old = aldi_nord.AldiNord().fetch("aldi-nord")
    assert old[0].description == "Aufgaben\n- Kasse\n\nProfil\nTeamgeist"
    assert old[1].description == ""  # its page answered something else


def test_aldi_empty_or_failed_answers_are_not_an_empty_board(monkeypatch):
    serve(
        monkeypatch,
        None,
        posts=lambda u, kw: FakeResp(data=aldi_answer([], 0)),
    )
    with pytest.raises(SoftBlocked):
        aldi_nord.AldiNord().fetch("aldi-nord")

    # a total with no postings behind it is a blocked answer, not a count
    def broken(url, kw):
        if "aldi-nord.de" in url and kw["json"]["page"] > 1:
            return FakeResp(data={"total": 23, "results": []})
        return FakeResp(data=aldi_answer([aldi_row(1)], 23))

    serve(monkeypatch, None, posts=broken)
    with pytest.raises(SoftBlocked):
        aldi_nord.AldiNord().fetch("aldi-nord")

    def down(url, kw):
        r = FakeResp(data={"statusCode": 502})
        r.status_code = 502

        def boom():
            raise http.requests.HTTPError("502")

        r.raise_for_status = boom
        return r

    serve(monkeypatch, None, posts=down)
    with pytest.raises(http.requests.HTTPError):
        aldi_nord.AldiNord().fetch("aldi-nord")


# BWI ----------------------------------------------------------------------


def bwi_teaser(slug, title, place):
    return f"""
    <div class="jobTeaser">
    <div class="jobTeaserContent">
		<a class="jobTeaserLink" href="/karriere/stellenangebote/job/{slug}">
			<div class="jobTeaserBody" tabindex="-1">
				<div class="jobTeaserTitle hyphens" tabindex="-1">
					{title}
				</div>
			</div>
			<div class="jobTeaserFooter">
				<div class="jobTeaserLocation">
					{place}
				</div>
			</div>
		</a>
	</div>
	<a class="jobTeaserSharingLink icon-xing" href="https://www.xing.com/spi/shares/new?url=https://www.bwi.de/karriere/stellenangebote/job/{slug}"></a>
    </div>"""


BWI_ITEMS = [
    (
        "sap-developer-mdg-m-w-d-72121",
        "SAP Developer MDG (m/w/d)",
        "bundesweit",
    ),
    (
        "lead-software-entwickler-m-w-d-72127",
        "Lead Software-Entwickler &amp; Architekt (m/w/d)",
        "in Bonn, Berlin",
    ),
]


def bwi_list(items, with_ld=True):
    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": i,
                    "url": f"https://www.bwi.de/karriere/stellenangebote/job/{s}",
                }
                for i, (s, _, _) in enumerate(items, 1)
            ],
        },
    }
    head = (
        f'<script type="application/ld+json">{json.dumps(ld)}</script>'
        if with_ld
        else ""
    )
    return head + "".join(bwi_teaser(*i) for i in items)


@pytest.mark.parametrize(
    "url,ok",
    [
        (
            "https://www.bwi.de/karriere/stellenangebote/job/sap-developer-mdg-m-w-d-72121",
            True,
        ),
        (
            "https://bwi.de/karriere/stellenangebote/job/sap-developer-mdg-m-w-d-72121?x=1",
            True,
        ),
        ("https://www.bwi.de/karriere/stellenangebote", False),
        ("https://www.bwi.de/karriere/stellenangebote/job/", False),
        ("https://www.bwi.de/karriere/jobs/x-72121", False),
        ("https://example.com/karriere/stellenangebote/job/x-72121", False),
    ],
)
def test_bwi_url_classification(url, ok):
    assert bwi.Bwi().board_from_url(url) == ("bwi" if ok else None)


def test_bwi_board_key():
    check_board(bwi.Bwi(), "bwi", "bundeswehr")


def test_bwi_lists_the_open_teasers_not_the_json_ld(monkeypatch):
    # the CollectionPage names a closed posting the teasers do not show
    def handler(url, kw):
        n = kw["params"]["tx_bwi_joblist[page]"]
        if url.startswith("https://www.bwi.de/karriere/stellenangebote/job/"):
            return page("<html>nothing</html>")
        if n == 1:
            html = bwi_list(BWI_ITEMS)
            html = html.replace(
                '"itemListElement": [',
                '"itemListElement": [{"@type": "ListItem", "url": '
                '"https://www.bwi.de/karriere/stellenangebote/job/closed-1"},',
            )
            return page(html)
        if n == 2:
            return page(bwi_list([("a-b-72200", "Third (m/w/d)", "Ulm")]))
        return page("<html></html>")

    calls = serve(monkeypatch, handler)
    jobs = bwi.Bwi().fetch("bwi")
    assert [j.title for j in jobs] == [
        "SAP Developer MDG (m/w/d)",
        "Lead Software-Entwickler & Architekt (m/w/d)",
        "Third (m/w/d)",
    ]
    assert jobs[0].url == (
        "https://www.bwi.de/karriere/stellenangebote/job/"
        "sap-developer-mdg-m-w-d-72121"
    )
    assert jobs[1].location == "in Bonn, Berlin"
    assert all(j.company == "BWI GmbH" for j in jobs)
    assert not any("closed" in j.url for j in jobs)
    pages = [
        kw["params"]["tx_bwi_joblist[page]"]
        for u, kw in calls
        if "params" in kw
    ]
    assert pages == [1, 2, 3]


def test_bwi_fills_in_text_from_the_posting_page(monkeypatch):
    posting = ld_page(
        title="SAP Developer MDG (m/w/d)",
        description="<p>IT fuer die Bundeswehr</p>",
        datePosted="2026-12-10",
        hiringOrganization={"@type": "Organization", "name": "BWI GmbH"},
        jobLocation=[
            {
                "@type": "Place",
                "address": {
                    "addressLocality": "Berlin",
                    "addressCountry": "DE",
                },
            }
        ],
    )

    def handler(url, kw):
        if "/job/" in url:
            return posting
        n = kw["params"]["tx_bwi_joblist[page]"]
        return page(bwi_list(BWI_ITEMS[:1]) if n == 1 else "")

    serve(monkeypatch, handler)
    [j] = bwi.Bwi().fetch("bwi")
    assert j.description == "IT fuer die Bundeswehr"
    assert j.location == "Berlin, DE" and j.posted_at == "2026-12-10"


def test_bwi_empty_list_is_blocked(monkeypatch):
    serve(monkeypatch, lambda u, kw: page("<html>Wartung</html>"))
    with pytest.raises(SoftBlocked):
        bwi.Bwi().fetch("bwi")


# Deutsche Bahn ------------------------------------------------------------


def db_hit(jid, title, place, employer, until="28.02.2027", cms=14115252):
    slug = title.replace(" ", "-")
    return f"""<div class="o-searchpage__item focus-visible-is-within">
<a href="/de-de/Suche/{slug}-{cms}?jobId={jid}"
aria-label="Zum Stellenangebot {title}"
class="m-search-hit"
data-job-id="{jid}"
data-unpub-external-date="{until}"
data-unpub-internal-date="31.03.2027"
>
<header class="m-search-hit__header">
<h3 class="m-search-hit__title">
<span class="m-search-hit__title-text"
>
{title}
</span>
<span class="m-search-hit__badge m-search-hit__badge--v1">
neu
</span>
</h3>
</header>
<button class="m-search-hit__bookmark" track-interaction="x|{jid}"></button>
<ul class="m-search-hit__items">
<li class="m-search-hit__item">
<i class="g-ficon-careers g-ficon--xl u-mr-2" aria-label="Arbeitsort"></i>
{place}
</li>
<li class="m-search-hit__item">
<i class="g-ficon-careers g-ficon--xl u-mr-2"
aria-label="Arbeitgeber:in"></i>
{employer}
</li>
<li class="m-search-hit__item">
<i class="g-ficon g-ficon--91c g-ficon--xl u-mr-2"></i>
Startdatum: ab sofort
</li>
</ul>
</a> </div>
"""


def db_page(hits, total):
    return page(
        f'<div class="o-searchcareers__tabcontent--active" data-hits="{total}"'
        f' data-searchquery="">{"".join(hits)}</div>'
    )


@pytest.mark.parametrize(
    "url,ok",
    [
        (
            "https://db.jobs/de-de/Suche/Lokfuehrer-in-im-Personenverkehr-14115252?jobId=647237",
            True,
        ),
        ("https://db.jobs/en-en/Suche/Train-driver-14115252", True),
        ("https://db.jobs/de-de/Suche", False),
        ("https://db.jobs/de-de/dein-einstieg/abiturientenprogramm", False),
        ("https://db.jobs/service/search/de-de/5441588", False),
        ("https://www.bahn.de/de-de/Suche/x-1", False),
    ],
)
def test_db_url_classification(url, ok):
    v = deutschebahn.DeutscheBahn()
    assert v.board_from_url(url) == ("deutschebahn" if ok else None)


def test_db_board_key():
    check_board(deutschebahn.DeutscheBahn(), "deutschebahn", "bahn")


def test_db_parses_a_result_page():
    html = db_page(
        [
            db_hit(
                647237,
                "Lokführer:in &amp; Co",
                "Korbach, Bad Laasphe, Deutschland",
                "DB RegioNetz Verkehrs GmbH",
            ),
        ],
        1,
    ).text
    [h] = deutschebahn.parse_hits(html)
    assert h["id"] == "647237" and h["until"] == "2027-02-28"
    assert h["title"] == "Lokführer:in & Co"
    assert h["place"] == "Korbach, Bad Laasphe, Deutschland"
    assert h["employer"] == "DB RegioNetz Verkehrs GmbH"
    assert h["url"].startswith("https://db.jobs/de-de/Suche/")
    assert h["url"].endswith("?jobId=647237")


def test_db_pages_by_hundred_and_reads_the_other_end_past_the_cap(monkeypatch):
    monkeypatch.setattr(deutschebahn, "PAGE", 2)
    desc = [db_hit(i, f"Job {i}", "Kiel", "DB AG") for i in (5, 4, 3, 2)]
    asc = [db_hit(i, f"Job {i}", "Kiel", "DB AG") for i in (1, 2)]

    def handler(url, kw):
        p = kw["params"]
        assert url == deutschebahn.SEARCH and p["itemsPerPage"] == 2
        rows = desc if p["sort"].endswith("DESC") else asc
        n = p["pageNum"]
        return db_page(rows[n * 2 : n * 2 + 2], 5)

    calls = serve(monkeypatch, handler)
    monkeypatch.setattr(deutschebahn, "DETAIL_PER_RUN", 0)
    jobs = deutschebahn.DeutscheBahn().fetch("deutschebahn")
    assert sorted(j.title for j in jobs) == [f"Job {i}" for i in range(1, 6)]
    sorts = [kw["params"]["sort"] for _, kw in calls]
    assert sorts == ["pubExternalDate_tdt DESC"] * 3 + [
        "pubExternalDate_tdt ASC"
    ]
    assert jobs[0].company == "DB AG" and jobs[0].location == "Kiel"


def test_db_drops_postings_whose_end_date_has_passed(monkeypatch):
    old = (date.today() - timedelta(days=3)).strftime("%d.%m.%Y")
    hits = [
        db_hit(1, "Old", "Kiel", "DB AG", until=old),
        db_hit(2, "Open", "Kiel", "DB AG"),
    ]
    serve(monkeypatch, lambda u, kw: db_page(hits, 2))
    monkeypatch.setattr(deutschebahn, "DETAIL_PER_RUN", 0)
    [j] = deutschebahn.DeutscheBahn().fetch("deutschebahn")
    assert j.title == "Open"


def test_db_reads_posting_pages_and_refuses_an_empty_answer(monkeypatch):
    posting = ld_page(
        title="Open",
        description="<p>Fahren</p>",
        hiringOrganization={"name": "Deutsche Bahn AG"},
    )

    def handler(url, kw):
        if "/service/search/" in url:
            return db_page([db_hit(2, "Open", "Kiel", "DB AG")], 1)
        return posting

    serve(monkeypatch, handler)
    [j] = deutschebahn.DeutscheBahn().fetch("deutschebahn")
    assert j.description == "Fahren" and j.company == "Deutsche Bahn AG"

    serve(monkeypatch, lambda u, kw: page("<html>blocked</html>"))
    with pytest.raises(SoftBlocked):
        deutschebahn.DeutscheBahn().fetch("deutschebahn")


# Heckler & Koch -----------------------------------------------------------

HK_ID = "503009f6eb158aa84e5651eddc83d17c87a46ed20"
HK_ID2 = "49d9a264e151b08b2f8cd5bc13ada64abe61ea3e0"


def hk_card(pid, title):
    return f"""<a to="[object Object]" target="_blank" rel="noreferrer"
href="https://karriere.heckler-koch.com/jobposting/{pid}" class="
                group
                flex
              "><div class="text-secondary font-medium"><p>
                  Entwicklung/Konstruktion | Direkteinstieg
                </p> <h3 class="text-lg md:text-2xl">{title}</h3></div>
<i class="icon-chevron"></i></a>"""


HK_LIST = (
    '<a href="https://karriere.heckler-koch.com/de/jobposting/'
    + HK_ID
    + '/apply" class="x">Bewerben</a>'
    + hk_card(HK_ID, "Mitarbeiter Munitionsfertigung (m/w/d)")
    + hk_card(HK_ID2, "Konstrukteur &amp; Entwickler (m/w/d)")
    + hk_card(HK_ID, "Mitarbeiter Munitionsfertigung (m/w/d)")
)


@pytest.mark.parametrize(
    "url,ok",
    [
        (f"https://karriere.heckler-koch.com/jobposting/{HK_ID}", True),
        (f"https://karriere.heckler-koch.com/de/jobposting/{HK_ID}", True),
        (
            f"https://karriere.heckler-koch.com/de/jobposting/{HK_ID}/apply",
            False,
        ),
        ("https://karriere.heckler-koch.com/", False),
        (
            "https://www.heckler-koch.com/de/Unternehmen/Karriere/Stellenangebote",
            False,
        ),
        (f"https://example.com/jobposting/{HK_ID}", False),
    ],
)
def test_hk_url_classification(url, ok):
    v = heckler_koch.HecklerKoch()
    assert v.board_from_url(url) == ("heckler-koch" if ok else None)


def test_hk_board_key():
    check_board(heckler_koch.HecklerKoch(), "heckler-koch", "hk")


def test_hk_lists_each_posting_once_and_reads_its_page(monkeypatch):
    posting = ld_page(
        title="Mitarbeiter Munitionsfertigung (m/w/d)",
        description="<p>Munition</p>",
        datePosted="2026-12-09",
        hiringOrganization={"name": "Heckler & Koch GmbH"},
        jobLocation={
            "address": {
                "addressLocality": "Oberndorf am Neckar",
                "addressRegion": "BW",
            }
        },
    )

    def handler(url, kw):
        if url == heckler_koch.LIST:
            assert not kw.get("params")  # robots.txt closes query strings
            return page(HK_LIST)
        return posting if HK_ID in url else page("<html></html>")

    serve(monkeypatch, handler)
    jobs = heckler_koch.HecklerKoch().fetch("heckler-koch")
    assert [j.url for j in jobs] == [
        f"https://karriere.heckler-koch.com/jobposting/{HK_ID}",
        f"https://karriere.heckler-koch.com/jobposting/{HK_ID2}",
    ]
    a, b = jobs
    assert a.description == "Munition" and a.location == (
        "Oberndorf am Neckar, BW"
    )
    assert a.company == "Heckler & Koch GmbH" and a.posted_at == "2026-12-09"
    assert b.title == "Konstrukteur & Entwickler (m/w/d)"
    assert b.company == "Heckler & Koch" and b.description == ""


def test_hk_empty_page_is_blocked(monkeypatch):
    serve(monkeypatch, lambda u, kw: page("<html>Stellenangebote</html>"))
    with pytest.raises(SoftBlocked):
        heckler_koch.HecklerKoch().fetch("heckler-koch")


# Rheinmetall --------------------------------------------------------------


def rh_card(slug, jid, title, who):
    href = f"/en/job/{slug}/{jid}"
    return f"""<div class="flex gap-0.5 group"><a href="{href}" target="_blank"
rel="noreferrer" class="print-avoid-page-break
      hidden relative"><picture class="w-full"><img src="/Jobs/28366/x.jpg"
alt="28366"></picture></a> <div class="flex flex-col flex-grow p-4 bg-neutral">
<a href="{href}" target="_blank" rel="noreferrer"
class="print-avoid-page-break flex-grow pr-8"><div
class="text-sm font-bold mb-4"><div class="flex">Job</div></div>
<div class="text-sm font-bold md:text-xl mb-2">{title}</div>   </a>
<div class="flex justify-between items-end text-sm font-bold"><div
class="flex flex-col md:flex-row"><div class="flex flex-wrap mr-6">
    {who}
  </div> <!----></div> <a href="{href}" target="_blank" rel="noreferrer"
class="print-avoid-page-break flex items-end print:hidden"><i
class="icon-arrow"></i></a></div></div> <!----></div>"""


RH_P1 = [
    (
        "fertigungssteuerer_befristet__m_w_d_",
        941255,
        "Fertigungssteuerer befristet (m/w/d)",
        "Rheinmetall Landsysteme GmbH | Kassel",
    ),
    (
        "flugzeugmetaller_f_35__m_w_d_",
        957119,
        "Flugzeugmetaller F-35 (m/w/d)",
        "Rheinmetall Aviation Services GmbH | Weeze",
    ),
]
RH_P2 = [
    (
        "ingenieur_de_projet",
        1174967,
        "Ing&eacute;nieur de projet",
        "Rheinmetall Canada Inc. | Saint-Jean",
    )
]


def rh_page(n, cards):
    return page(
        f"<html><p>Page {n} of 1385 results</p>"
        + "".join(rh_card(*c) for c in cards)
        + "</html>"
    )


@pytest.mark.parametrize(
    "url,ok",
    [
        (
            "https://www.rheinmetall.com/en/job/flugzeugmetaller_f_35__m_w_d_/957119",
            True,
        ),
        (
            "https://www.rheinmetall.com/de/job/flugzeugmetaller_f_35__m_w_d_/957119",
            True,
        ),
        ("https://www.rheinmetall.com/pt_br/job/x/957119", True),
        ("https://www.rheinmetall.com/en/career/vacancies?page=2", False),
        ("https://www.rheinmetall.com/en/job/x", False),
        ("https://www.rheinmetall.com/en/press/x/957119", False),
        ("https://www.example.com/en/job/x/957119", False),
    ],
)
def test_rheinmetall_url_classification(url, ok):
    v = rheinmetall.Rheinmetall()
    assert v.board_from_url(url) == ("rheinmetall" if ok else None)


def test_rheinmetall_board_key():
    check_board(rheinmetall.Rheinmetall(), "rheinmetall", "rheinmetall-ag")


def test_rheinmetall_parses_a_list_page():
    rows = rheinmetall.parse_list(rh_page(1, RH_P1 + RH_P2).text)
    assert rows[0] == (
        "https://www.rheinmetall.com/en/job/fertigungssteuerer_befristet__m_w_d_/941255",
        "Fertigungssteuerer befristet (m/w/d)",
        "Rheinmetall Landsysteme GmbH",
        "Kassel",
    )
    assert len(rows) == 3 and rows[2][1] == "Ingénieur de projet"


def test_rheinmetall_pages_until_an_empty_page_and_reads_the_text(monkeypatch):
    posting = ld_page(
        title="Fertigungssteuerer befristet (m/w/d)",
        description="<p>Auftragsbearbeitung</p>",
        datePosted="2026-01-12 00:00:00",
        jobLocation={
            "address": {
                "addressLocality": ["Kassel"],
                "addressCountry": ["Germany"],
            }
        },
    )

    def handler(url, kw):
        if url == rheinmetall.LIST:
            n = kw["params"]["page"]
            cards = {1: RH_P1, 2: RH_P2}.get(n, [])
            return rh_page(n, cards)
        return posting if "941255" in url else page("<html></html>")

    calls = serve(monkeypatch, handler)
    jobs = rheinmetall.Rheinmetall().fetch("rheinmetall")
    assert [p["params"]["page"] for u, p in calls if "params" in p] == [
        1,
        2,
        3,
    ]
    assert len(jobs) == 3
    a = jobs[0]
    assert a.description == "Auftragsbearbeitung"
    assert a.location == "Kassel"  # the card's place, not the JSON-LD list
    assert a.company == "Rheinmetall Landsysteme GmbH"
    assert a.posted_at == "2026-01-12 00:00:00"


def test_rheinmetall_a_repeated_page_ends_the_walk_and_empty_is_blocked(
    monkeypatch,
):
    serve(monkeypatch, lambda u, kw: rh_page(1, RH_P1))
    monkeypatch.setattr(rheinmetall, "DETAIL_PER_RUN", 0)
    jobs = rheinmetall.Rheinmetall().fetch("rheinmetall")
    assert len(jobs) == 2

    serve(monkeypatch, lambda u, kw: page("<html>Page 1 of 0 results</html>"))
    with pytest.raises(SoftBlocked):
        rheinmetall.Rheinmetall().fetch("rheinmetall")


# TKMS ---------------------------------------------------------------------

TK_SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
<url>
<loc>https://jobs.tkmsgroup.com/en</loc>
<xhtml:link rel="alternate" hreflang="de"
 href="https://jobs.tkmsgroup.com/de" />
<lastmod>2026-12-09T18:21:53.583Z</lastmod>
</url>
<url>
<loc>https://jobs.tkmsgroup.com/en/job/Quality-Manager-Santa-Fe-Springs/JR106546</loc>
<xhtml:link rel="alternate" hreflang="de"
 href="https://jobs.tkmsgroup.com/de/job/Quality-Manager-Santa-Fe-Springs" />
</url>
<url>
<loc>https://jobs.tkmsgroup.com/en/job/Beschichtungsexperte-m_w_d-Kiel/979272</loc>
</url>
<url>
<loc>https://jobs.tkmsgroup.com/en/job/Beschichtungsexperte-m_w_d-Kiel/979272</loc>
</url>
<url>
<loc>https://jobs.tkmsgroup.com/en/page/about-us</loc>
</url>
</urlset>"""


@pytest.mark.parametrize(
    "url,ok",
    [
        (
            "https://jobs.tkmsgroup.com/de/job/Beschichtungsexperte-m_w_d-Kiel/979272",
            True,
        ),
        (
            "https://jobs.tkmsgroup.com/en/job/Quality-Manager-Santa-Fe-Springs/JR106546",
            True,
        ),
        ("https://jobs.tkmsgroup.com/de", False),
        ("https://jobs.tkmsgroup.com/api/filter/query", False),
        ("https://jobs.tkmsgroup.com/de/job/x", False),
        ("https://www.tkms.com/de/job/x/979272", False),
    ],
)
def test_tkms_url_classification(url, ok):
    assert tkms.Tkms().board_from_url(url) == ("tkms" if ok else None)


def test_tkms_board_key():
    check_board(tkms.Tkms(), "tkms", "thyssenkrupp")


def test_tkms_lists_the_sitemap_and_never_touches_the_api(monkeypatch):
    posting = ld_page(
        title="Beschichtungsexperte (m/w/d)",
        description="<p>Beschichten</p>",
        datePosted="2026-12-10",
        hiringOrganization={"name": "TKMS GmbH"},
        jobLocation=[
            {
                "address": {
                    "addressLocality": "Kiel",
                    "addressRegion": "Schleswig-Holstein",
                    "addressCountry": "Deutschland",
                }
            }
        ],
    )

    def handler(url, kw):
        if url == tkms.SITEMAP:
            return page(TK_SITEMAP)
        return posting if "979272" in url else page("<html></html>")

    calls = serve(monkeypatch, handler)
    jobs = tkms.Tkms().fetch("tkms")
    assert [j.url for j in jobs] == [
        "https://jobs.tkmsgroup.com/en/job/Quality-Manager-Santa-Fe-Springs/JR106546",
        "https://jobs.tkmsgroup.com/en/job/Beschichtungsexperte-m_w_d-Kiel/979272",
    ]
    a, b = jobs
    assert a.title == "Quality Manager Santa Fe Springs"  # from the address
    assert a.company == "TKMS" and a.location == ""
    assert b.title == "Beschichtungsexperte (m/w/d)"
    assert b.location == "Kiel, Schleswig-Holstein, Deutschland"
    assert b.description == "Beschichten" and b.company == "TKMS GmbH"
    assert not any("/api/" in u for u, _ in calls)


def test_tkms_caps_the_pages_it_reads_per_run(monkeypatch):
    monkeypatch.setattr(tkms, "DETAIL_PER_RUN", 1)
    seen = []

    def handler(url, kw):
        if url == tkms.SITEMAP:
            return page(TK_SITEMAP)
        seen.append(url)
        return page("<html></html>")

    serve(monkeypatch, handler)
    tkms.Tkms().fetch("tkms")
    assert len(seen) == 1


def test_tkms_sitemap_without_postings_is_blocked(monkeypatch):
    serve(
        monkeypatch,
        lambda u, kw: page(
            "<urlset><url><loc>https://jobs.tkmsgroup.com/en</loc></url></urlset>"
        ),
    )
    with pytest.raises(SoftBlocked):
        tkms.Tkms().fetch("tkms")
