import jobspy
from jobspy.model import Country, Site

from scraper import INDONESIA_SITES, SOURCE_HELP, SOURCE_LABELS, SUPPORTED_SITES, build_kwargs_for_site
from utils import build_manual_search_links, glassdoor_supports_country


def kwargs_for(site, **changes):
    values = dict(
        search_term="GIS analyst", location="Jakarta", country_indeed="indonesia", results_wanted=15, hours_old=72,
    )
    return build_kwargs_for_site(site=site, **{**values, **changes})


def test_every_board_except_google_is_offered():
    # JobSpy still ships the Google adapter, but it returns nothing.
    assert set(SUPPORTED_SITES) == {site.value for site in Site} - {"google"}
    assert set(SOURCE_LABELS) == set(SOURCE_HELP) == set(SUPPORTED_SITES)
    assert set(INDONESIA_SITES) <= set(SUPPORTED_SITES)


def test_arguments_are_accepted_by_the_installed_jobspy(monkeypatch):
    class FakeScraper:
        error, warnings = None, []
        log = type("Log", (), {"info": staticmethod(lambda message: None)})

        def scrape(self, scraper_input):
            seen.append(scraper_input)
            return []

    seen = []
    monkeypatch.setattr(jobspy, "SCRAPER_MAPPING", {site: FakeScraper for site in Site})
    for site in SUPPORTED_SITES:
        jobspy.scrape_jobs(**kwargs_for(site))
    assert len(seen) == len(SUPPORTED_SITES)
    assert seen[0].country_indeed is Country.INDONESIA


def test_country_is_sent_only_to_boards_that_use_it():
    with_country = {site for site in SUPPORTED_SITES if "country_indeed" in kwargs_for(site)}
    assert with_country == {"indeed", "glassdoor", "seek"}


def test_glassdoor_country_support():
    assert not glassdoor_supports_country("Indonesia")
    assert glassdoor_supports_country("singapore")
    assert not glassdoor_supports_country("Atlantis")


def test_manual_links_use_role_and_city():
    links = dict(build_manual_search_links("Data Analyst", "Surabaya, Jawa Timur", 168))
    assert links["JobStreet"] == "https://id.jobstreet.com/id/data-analyst-jobs/in-Surabaya"
    assert links["Kalibrr"].endswith("/data-analyst")
    assert "keyword=Data+Analyst" in links["Glints"]
    assert dict(build_manual_search_links("GIS", "Indonesia", 0))["JobStreet"].endswith("/id/gis-jobs")
