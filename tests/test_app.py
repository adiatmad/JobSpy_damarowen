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


def statuses(app):
    return [box for box in app.selectbox if box.label == "Status lamaran"]


def save_first_job(app):
    next(button for button in app.button if button.label == "Simpan").click()
    return app.run()


def test_guide_names_only_things_that_exist(fake_boards):
    app = search(AppTest.from_file(APP, default_timeout=60).run())
    guide = Path(APP).with_name("guide.py").read_text(encoding="utf-8")
    screen = Path(APP).read_text(encoding="utf-8")
    for name in ("Unduh catatan lowongan", "Karier perusahaan", "Cari juga di", "Daftar saya", "Detail", "Simpan"):
        assert name in guide and name in screen
    assert "Cara membaca hasil" in [box.label for box in app.expander]


def test_first_screen_and_empty_keyword(fake_boards):
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    next(button for button in app.button if button.label == "Cari lowongan").click()
    app.run()
    assert "Isi posisi" in texts(app.error)


def test_search_shows_jobs_and_names_the_blocked_board(fake_boards):
    app = search(AppTest.from_file(APP, default_timeout=60).run())
    assert not app.exception
    assert "4 lowongan untuk “data analyst”" in texts(app.header)
    assert "JobStreet / SEEK** menolak" in texts(app.warning)
    assert "id.jobstreet.com" in texts(app.warning)
    assert "Data Analyst indeed" in texts(app.markdown)
    assert "Di atas UMK" in texts(app.markdown)
    assert "Sopir" not in texts(app.markdown)

    next(box for box in app.checkbox if box.label == "Tampilkan juga 2 lowongan yang kurang cocok").check()
    app.run()
    assert "Sopir" in texts(app.markdown)


def test_saved_jobs_belong_to_one_visitor(fake_boards):
    first = search(AppTest.from_file(APP, default_timeout=60).run())
    assert not statuses(first)
    save_first_job(first)
    assert not first.exception
    assert "Unduh daftarnya" in texts(first.toast)
    assert "1 lowongan ada di **Daftar saya**" in texts(first.caption)
    statuses(first)[0].set_value("Dilamar")
    first.run()
    assert "Dilamar: 1" in texts(first.caption)
    assert [box.value for box in statuses(first)] == ["Dilamar", "Dilamar"], "both tabs show the same status"

    second = search(AppTest.from_file(APP, default_timeout=60).run())
    assert second.session_state["saved"].empty
    assert "Daftarmu masih kosong" in texts(second.info)

    # Changing it back in the saved list removes it everywhere.
    statuses(first)[-1].set_value(saved_jobs.NEW)
    first.run()
    assert first.session_state["saved"].empty
    assert "Dihapus" in texts(first.toast)


def test_listing_text_is_not_read_as_markdown(fake_boards, monkeypatch):
    original = scraper.scrape_jobs

    def with_markup(**kwargs):
        frame = original(**kwargs)
        frame["title"] = frame["title"].replace("Data Analyst indeed", "Data Analyst [x](https://bad.test) $1$")
        return frame

    monkeypatch.setattr(scraper, "scrape_jobs", with_markup)
    app = search(AppTest.from_file(APP, default_timeout=60).run())
    assert "](https://bad.test)" not in texts(app.markdown)


def test_repeated_search_does_not_ask_the_boards_again(fake_boards, monkeypatch):
    calls, original = [], scraper.scrape_jobs
    monkeypatch.setattr(scraper, "scrape_jobs", lambda **kwargs: calls.append(1) or original(**kwargs))
    for _visitor in range(2):
        app = AppTest.from_file(APP, default_timeout=60).run()
        app.text_input[0].set_value("cache test")
        next(button for button in app.button if button.label == "Cari lowongan").click()
        app.run()
        assert not app.exception
    assert len(calls) == 2, "one call for each of the two boards"

    # A failed board is asked again, so the visitor can retry.
    calls.clear()
    for _visitor in range(2):
        search(AppTest.from_file(APP, default_timeout=60).run())
    assert len(calls) == 6


def test_list_survives_download_and_upload():
    jobs = pd.DataFrame([
        {"status": "Dilamar", "title": "=HYPERLINK(1)", "job_url": "https://x.test/A"},
        {"status": saved_jobs.NEW, "title": "Not saved", "job_url": "https://x.test/B"},
    ])
    saved = saved_jobs.update_statuses(saved_jobs.empty_list(), jobs)
    content = saved_jobs.to_csv(saved)
    assert b"'=HYPERLINK" in content
    pd.testing.assert_frame_equal(saved_jobs.from_csv(content), saved)
    # Setting a job back to NEW removes it.
    assert saved_jobs.update_statuses(saved, saved.assign(status=saved_jobs.NEW)).empty


def test_upload_rejects_other_files_and_bad_rows():
    for content in (b"", b"a,b\n1,2\n", b"\xff\xfe\x00"):
        with pytest.raises(ValueError, match="File ini"):
            saved_jobs.from_csv(content)
    content = b"status,title,job_url\nDilamar,Bad,javascript:alert(1)\nHacked,Bad,https://x.test/1\nDilamar,Good,https://x.test/2\n"
    assert saved_jobs.from_csv(content)["title"].tolist() == ["Good"]


def test_every_search_folds_the_form(fake_boards):
    app = search(AppTest.from_file(APP, default_timeout=60).run())
    assert app.session_state["form_open"] is False
    app.session_state["form_open"] = True
    app = search(app.run())
    assert app.session_state["form_open"] is False
