import pandas as pd

import search_engine
from scraper import ScrapeResult


def test_classify_error():
    assert search_engine.classify_error("waktu habis (60 detik)") == "TIMEOUT"
    assert search_engine.classify_error("HTTP 403 forbidden") == "BLOCKED"
    assert search_engine.classify_error("429 too many requests") == "RATE_LIMITED"
    assert search_engine.classify_error("connection reset by peer") == "NETWORK_ERROR"


def test_search_sources_records_success_and_empty_and_attempts(monkeypatch):
    frames = {
        "indeed": pd.DataFrame([{"title": "GIS Analyst", "job_url": "https://example.com/1"}]),
        "linkedin": pd.DataFrame(),
    }

    def fake_scrape_one_site_detailed(**kwargs):
        return ScrapeResult(frames[kwargs["site"]], None, 1)

    monkeypatch.setattr(search_engine, "scrape_one_site_detailed", fake_scrape_one_site_detailed)

    result = search_engine.search_sources(
        ["indeed", "linkedin"], search_term="GIS Analyst", location="Indonesia",
        country_indeed="Indonesia", results_wanted=10, hours_old=72,
    )

    assert len(result.jobs) == 1
    assert [item.status for item in result.sources] == ["SUCCESS", "EMPTY"]
    assert result.sources[0].result_count == 1
    assert result.sources[1].result_count == 0
    assert result.sources[0].attempts == 1


def test_blocked_board_is_reported_and_partial_results_are_kept(monkeypatch):
    blocked = "response status code 403 (blocked: use a proxy)"
    limited = "response status code 429 (blocked: use a proxy)"
    outcomes = {
        "seek": ScrapeResult(None, blocked, 1),
        "linkedin": ScrapeResult(pd.DataFrame([{"title": "A", "job_url": "https://x/1"}]), limited, 1),
        "indeed": ScrapeResult(None, limited, 1),
    }
    monkeypatch.setattr(search_engine, "scrape_one_site_detailed", lambda **kwargs: outcomes[kwargs["site"]])

    result = search_engine.search_sources(
        list(outcomes), search_term="A", location="", country_indeed="indonesia", results_wanted=10, hours_old=72,
    )

    assert [item.status for item in result.sources] == ["BLOCKED", "PARTIAL", "RATE_LIMITED"]
    assert len(result.jobs) == 1


def test_scraper_reads_errors_that_jobspy_does_not_raise(monkeypatch):
    import scraper

    def fake_scrape_jobs(**kwargs):
        calls.append(kwargs)
        frame = pd.DataFrame(rows)
        frame.attrs = {"errors": {"seek": "response status code 403 (blocked: use a proxy)"}, "warnings": {}}
        return frame

    monkeypatch.setattr(scraper, "scrape_jobs", fake_scrape_jobs)
    for rows, has_frame in (([], False), ([{"title": "A"}], True)):
        calls = []
        outcome = scraper.scrape_one_site_detailed("seek", "A", "", "indonesia", 10, 72)
        assert "403" in outcome.error
        assert (outcome.dataframe is not None) is has_frame
        assert len(calls) == 1, "a blocked board must not be asked again"
