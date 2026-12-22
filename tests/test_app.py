"""Drive the real screen with fake search results."""

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import saved_jobs
import scraper

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def fake_boards(monkeypatch):
    today = pd.Timestamp.now().strftime("%Y-%m-%d")

    def scrape_jobs(**kwargs):
        site = kwargs["site_name"][0]
        rows = [] if site == "seek" else [
            {"site": site, "title": f"Data Analyst {site}", "company": "PT Contoh", "location": "Jakarta, JW, Indonesia",
             "date_posted": today, "job_url": f"https://{site}.test/Job/1", "description": "Gaji 8-10 juta", "is_remote": False},
            {"site": site, "title": "Sopir", "company": f"CV {site}", "location": "Bandung", "date_posted": today,
             "job_url": f"https://{site}.test/Job/2", "description": None, "is_remote": False},
        ]
        frame = pd.DataFrame(rows)
        frame.attrs = {"errors": {"seek": "response status code 403 (blocked)"} if site == "seek" else {}, "warnings": {}}
        return frame

    monkeypatch.setattr(scraper, "scrape_jobs", scrape_jobs)


def search(app):
    app.text_input[0].set_value("data analyst")
    next(box for box in app.checkbox if box.label.startswith("JobStreet")).check()
    next(button for button in app.button if button.label == "Cari lowongan").click()
    return app.run()


def texts(elements):
    return " ".join(str(element.value) for element in elements)


def test_first_screen_and_empty_keyword(fake_boards):
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    next(button for button in app.button if button.label == "Cari lowongan").click()
    app.run()
    assert "Isi posisi" in texts(app.error)


def test_search_shows_jobs_and_names_the_blocked_board(fake_boards):
    app = search(AppTest.from_file(APP, default_timeout=60).run())
    assert not app.exception
    assert "4 lowongan untuk “data analyst”" in texts(app.subheader)
    assert "JobStreet / SEEK** menolak" in texts(app.warning)
    assert "Rp 8 juta – Rp 10 juta (di atas UMK)" in texts(app.markdown)
    assert any(box.label == "Tampilkan juga 2 lowongan yang kurang cocok" for box in app.checkbox)


def test_saved_jobs_belong_to_one_visitor(fake_boards):
    first = search(AppTest.from_file(APP, default_timeout=60).run())
    jobs = first.session_state["jobs"].assign(status="Dilamar")
    first.session_state["saved"] = saved_jobs.update_statuses(saved_jobs.empty_list(), jobs)
    first.session_state["results_version"] += 1
    first.run()
    assert not first.exception
    assert "Dilamar: 4" in texts(first.caption)

    second = search(AppTest.from_file(APP, default_timeout=60).run())
    assert second.session_state["saved"].empty
    assert "Daftarmu masih kosong" in texts(second.info)


def test_list_survives_download_and_upload():
    jobs = pd.DataFrame([
        {"status": "Dilamar", "title": "=HYPERLINK(1)", "job_url": "https://x.test/A"},
        {"status": "Baru", "title": "Not saved", "job_url": "https://x.test/B"},
    ])
    saved = saved_jobs.update_statuses(saved_jobs.empty_list(), jobs)
    content = saved_jobs.to_csv(saved)
    assert b"'=HYPERLINK" in content
    pd.testing.assert_frame_equal(saved_jobs.from_csv(content), saved)
    # Setting a job back to "Baru" removes it.
    assert saved_jobs.update_statuses(saved, saved.assign(status="Baru")).empty


def test_upload_rejects_other_files_and_bad_rows():
    for content in (b"", b"a,b\n1,2\n", b"\xff\xfe\x00"):
        with pytest.raises(ValueError, match="File ini"):
            saved_jobs.from_csv(content)
    content = b"status,title,job_url\nDilamar,Bad,javascript:alert(1)\nHacked,Bad,https://x.test/1\nDilamar,Good,https://x.test/2\n"
    assert saved_jobs.from_csv(content)["title"].tolist() == ["Good"]
