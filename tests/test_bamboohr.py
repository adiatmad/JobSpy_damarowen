"""Read a small file with the same columns as the public one, and drive the screen with it."""

from pathlib import Path

import pandas as pd
import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

import bamboohr
import scraper
from salary import find_salary

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def job(number, title, location=None, country=None, **changes):
    return {
        "url": f"https://org{number}.bamboohr.com/careers/{number}", "title": title, "company": f"Org {number}",
        "location": location, "country_iso": country, "workplace_type": None, "is_remote": None,
        "posted_at": pd.Timestamp(f"2026-12-{number:02d}", tz="UTC"), "salary_min": None, "salary_max": None,
        "salary_currency": None, "salary_period": None, "is_stale": False,
        "fetched_at": pd.Timestamp("2026-12-22 14:30", tz="UTC"), "description": f"About job {number}", **changes,
    }


@pytest.fixture
def data_file(tmp_path):
    path = tmp_path / "jobs.parquet"
    pd.DataFrame([
        job(1, "Communications Specialist", country="ID", salary_min=240e6, salary_max=240e6, salary_currency="IDR", salary_period="YEAR"),
        job(2, "Teacher", "Badung, Bali"),
        job(3, "Country Lead, Indonesia"),
        job(4, "Java Developer", "Port Moresby, Papua New Guinea", "PG"),
        job(5, "GIS Officer", "Singapore", "SG", is_remote=True),
        job(6, "Closed job", "Jakarta", "ID", is_stale=True),
        job(7, "Bad link", "Jakarta", "ID", url="javascript:alert(1)"),
        job(8, "Analyst", "Bali, Cameroon", "CM"),
    ]).astype({"salary_min": "float64", "salary_max": "float64"}).to_parquet(path)
    return path


def titles(frame):
    return frame["title"].tolist()


def test_indonesia_means_country_city_or_title(data_file):
    listing = bamboohr.read_jobs(data_file)
    found = bamboohr.find_jobs(listing.jobs, location="Indonesia")
    assert titles(found) == ["Country Lead, Indonesia", "Teacher", "Communications Specialist"], "newest first"
    assert found["location"].tolist() == ["Indonesia", "Badung, Bali", "Indonesia"]
    assert found["description"].tolist() == ["About job 3", "About job 2", "About job 1"]
    assert listing.checked_on == "2026-12-22"


def test_closed_jobs_and_other_links_are_left_out(data_file):
    jobs = bamboohr.read_jobs(data_file).jobs
    assert not {"Closed job", "Bad link"} & set(titles(jobs))


def test_keyword_and_other_places(data_file):
    jobs = bamboohr.read_jobs(data_file).jobs
    assert titles(bamboohr.find_jobs(jobs, "guru", "Indonesia")) == ["Teacher"], "Indonesian words match English titles"
    assert titles(bamboohr.find_jobs(jobs, "", "singapore")) == ["GIS Officer"]
    assert titles(bamboohr.find_jobs(jobs, "gis")) == ["GIS Officer"]
    assert bamboohr.find_jobs(jobs, "gis", "Indonesia").empty
    assert bamboohr.find_jobs(jobs, "", "(").empty


@pytest.mark.parametrize("text, monthly", [
    ("Salary: IDR 240,000,000, KSH 2,956,981 gross per annum", 20_000_000),
    ("Salary: IDR 120,000,000 per bulan", 120_000_000),
    ("Gaji Rp 5.000.000, cuti 12 hari per tahun", 5_000_000),
])
def test_yearly_salary_in_a_description(text, monthly):
    assert find_salary({"description": text}).monthly_idr == monthly


def open_tab(term="", location="Indonesia"):
    app = AppTest.from_file(APP, default_timeout=60).run()
    next(box for box in app.text_input if box.key == "company_term").set_value(term)
    next(box for box in app.text_input if box.label == "Lokasi lowongan").set_value(location)
    next(button for button in app.button if button.label == "Tampilkan lowongan").click()
    return app.run()


def texts(elements):
    return " ".join(str(element.value) for element in elements)


def test_screen_shows_and_saves_company_jobs(data_file, monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setattr(bamboohr, "download_jobs", lambda: bamboohr.read_jobs(data_file))
    app = open_tab()
    assert not app.exception
    assert "3 lowongan" in texts(app.subheader)
    assert "Data per 22 Des 2026" in texts(app.caption)
    assert "Rp 20 juta" in texts(app.markdown).replace("\\", "")
    next(button for button in app.button if button.label == "Simpan").click()
    app.run()
    assert not app.exception
    assert app.session_state["saved"]["source"].tolist() == ["BambooHR"]


def test_a_job_that_is_in_the_file_twice_is_shown_once(tmp_path, monkeypatch):
    st.cache_resource.clear()
    path = tmp_path / "jobs.parquet"
    # The second link is the same page with a tracking code.
    pd.DataFrame([
        job(1, "Teacher", "Jakarta", "ID"), job(1, "Teacher", "Jakarta", "ID"),
        job(1, "Teacher", "Jakarta", "ID", url="https://org1.bamboohr.com/careers/1?utm_source=x"),
    ]).to_parquet(path)
    monkeypatch.setattr(bamboohr, "download_jobs", lambda: bamboohr.read_jobs(path))
    app = open_tab()
    assert not app.exception
    assert "1 lowongan" in texts(app.subheader)


def test_screen_says_when_the_file_cannot_be_read(monkeypatch):
    st.cache_resource.clear()

    def fail():
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(bamboohr, "download_jobs", fail)
    app = open_tab()
    assert not app.exception
    assert "sedang tidak bisa dibaca" in texts(app.warning)


def test_one_press_repeats_the_search_on_bamboohr(data_file, monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setattr(bamboohr, "download_jobs", lambda: bamboohr.read_jobs(data_file))
    monkeypatch.setattr(scraper, "scrape_jobs", lambda **kwargs: pd.DataFrame())
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.text_input[0].set_value("teacher")
    next(button for button in app.button if button.label == "Cari lowongan").click()
    app.run()
    next(button for button in app.button if button.label == "Cari “teacher” di BambooHR").click()
    app.run()
    assert not app.exception
    assert app.session_state["tab"] == "Karier perusahaan"
    assert "1 lowongan" in texts(app.subheader) and "Teacher" in texts(app.markdown)
    assert next(box for box in app.text_input if box.key == "company_term").value == "teacher"
    assert "google.com/search?q=%22teacher%22+%22Indonesia%22" in texts(app.markdown), "the general search stays one press away"


class FakeResponse:
    def __init__(self, result=None, status_code=200):
        self.status_code, self.is_redirect, self.result = status_code, status_code == 302, result

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(self.status_code)

    def json(self):
        return {"meta": {}, "result": self.result}


@pytest.fixture
def career_site(monkeypatch):
    """Answers copied from live career pages on 23 December 2026, shortened."""
    listed = {"id": "73", "jobOpeningName": "Communications Specialist ", "location": {"city": None, "state": "."},
              "atsLocation": {"country": "Indonesia", "state": None, "province": None, "city": None}, "locationType": "1"}
    detail = {**listed, "datePosted": "2026-12-17", "compensation": "IDR 12,000,000", "description": "<p><b>About</b> us</p>"}
    pages = {
        "350/careers/company-info": FakeResponse({"name": "350.org"}),
        "350/careers/list": FakeResponse([listed, {**listed, "id": "74", "jobOpeningName": "Campaigner"}]),
        "350/careers/73/detail": FakeResponse({"jobOpening": detail}),
        "350/careers/74/detail": FakeResponse(status_code=500),
        "350/careers/99/detail": FakeResponse(status_code=404),
    }

    def get(url, **kwargs):
        assert url.startswith("https://") and kwargs["allow_redirects"] is False
        company, path = url.removeprefix("https://").split(".bamboohr.com/")
        return pages.get(f"{company}/{path}", FakeResponse(status_code=302))

    monkeypatch.setattr(bamboohr.requests, "get", get)


@pytest.mark.parametrize("text, expected", [
    ("https://350.bamboohr.com/careers/73?source=x", ("350", "73")),
    ("C40.bamboohr.com", ("c40", "")),
    ("http://org.bamboohr.com/jobs/", ("org", "")),
    ("https://www.bamboohr.com/careers/", None), ("climate", None), ("https://bamboohr.com.evil.test", None),
])
def test_links(text, expected):
    assert bamboohr.parse_link(text) == expected


def test_reads_a_company_or_one_job_directly(career_site):
    jobs = bamboohr.read_company("350").jobs
    assert jobs["title"].tolist() == ["Communications Specialist", "Campaigner"], "a failed detail page keeps the job"
    first = jobs.iloc[0]
    assert (first["company"], first["location"], first["date_posted"]) == ("350.org", "Indonesia", "2026-12-17")
    assert first["description"] == "Salary: IDR 12,000,000\n\n**About** us"
    assert bamboohr.read_company("350", "73").jobs["job_url"].tolist() == ["https://350.bamboohr.com/careers/73"]
    for missing in (("350", "99"), ("nobody", "")):
        with pytest.raises(LookupError):
            bamboohr.read_company(*missing)


def test_screen_accepts_a_link(career_site):
    st.cache_data.clear()
    app = open_tab("https://350.bamboohr.com/careers", "Singapore")
    assert not app.exception
    assert "2 lowongan" in texts(app.subheader)
    assert "Rp 12 juta" in texts(app.markdown).replace("\\", "")
    assert "google.com/search" not in " ".join(line for line in texts(app.markdown).splitlines() if "perusahaan lain di" in line)
    app = open_tab("https://nobody.bamboohr.com/careers")
    assert "tidak ada di BambooHR" in texts(app.info)
