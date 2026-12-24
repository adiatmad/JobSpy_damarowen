import csv
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

import salary
from pipeline import categorize_work_type, deduplicate_jobs, normalize_job_url, tidy_location, validate_jobs
from salary import compare_with_umk, find_salary, find_umk


@pytest.fixture(autouse=True)
def in_2026(monkeypatch):
    monkeypatch.setattr(salary, "today", lambda: date(2026, 12, 24))


@pytest.mark.parametrize("text, expected", [
    ("Gaji 5,5 juta", 5_500_000),
    ("Gaji 5.5 - 7.5 jt", 6_500_000),
    ("Gaji Rp 5.000.000 - Rp 7.500.000 per bulan", 6_250_000),
    ("Gaji pokok Rp 5.000.000,00", 5_000_000),
    ("Salary: IDR 12,000,000", 12_000_000),
    ("Rp 6 juta - Rp 8 juta", 7_000_000),
])
def test_salary_in_description(text, expected):
    assert find_salary({"description": text}).monthly_idr == expected


@pytest.mark.parametrize("text", [
    "Perusahaan dengan omzet 500 juta", "Bonus 10 juta", "Gaji menarik dan tunjangan 1-3 juta",
    "Pengalaman 1 - 2 tahun", "", None,
    "Kami melayani 2-3 juta pelanggan", "Omzet Rp 50.000.000 - Rp 100.000.000 per bulan", "Target penjualan Rp 100 - 200 juta per bulan",
    "Modal 10-20 juta disediakan", "Investasi awal Rp 5.000.000 - Rp 10.000.000", "Mengelola anggaran Rp 100 juta - Rp 200 juta",
])
def test_other_amounts_are_not_a_salary(text):
    assert find_salary({"description": text}) is None


@pytest.mark.parametrize("text, expected", [
    ("Gaji Rp. 4.500.000,- s/d Rp. 5.500.000,-", "Rp 4,5 juta – Rp 5,5 juta"),
    ("Gaji: Rp 4.500.000,- - Rp 5.500.000,-", "Rp 4,5 juta – Rp 5,5 juta"),
    ("Gaji Rp5.000.000/bulan - Rp7.000.000/bulan", "Rp 5 juta – Rp 7 juta"),
    ("Gaji Rp 5 juta s.d. Rp 7 juta", "Rp 5 juta – Rp 7 juta"),
    ("Salary: Rp 5,000,000 ~ Rp 7,000,000", "Rp 5 juta – Rp 7 juta"),
    ("Gaji mulai dari Rp 5.000.000", "Mulai Rp 5 juta"),
    ("Gaji hingga 10 juta", "Hingga Rp 10 juta"),
    ("Gaji Rp 350.000 per hari", "Rp 350.000 / hari"),
    ("Upah Rp 750.000/minggu", "Rp 750.000 / minggu"),
    ("Gaji Rp 6.000.000 per bulan, kerja 5 hari per minggu", "Rp 6 juta"),
])
def test_the_ways_people_write_a_salary(text, expected):
    assert find_salary({"description": text}).text == expected


def test_a_daily_wage_or_an_upper_limit_is_not_compared_as_a_monthly_salary():
    for text in ("Gaji Rp 350.000 per hari", "Gaji hingga 10 juta"):
        assert compare_with_umk(find_salary({"description": text}), "Jakarta") == ""
    assert compare_with_umk(find_salary({"description": "Gaji hingga 5 juta"}), "Jakarta") == "Di bawah UMK"


def test_job_board_salary_wins_over_description():
    row = {"min_amount": 9e6, "max_amount": 12e6, "currency": "IDR", "interval": "monthly", "description": "Gaji 1-2 juta"}
    assert find_salary(row).text == "Rp 9 juta – Rp 12 juta"
    assert find_salary({**row, "max_amount": float("nan")}).text == "Mulai Rp 9 juta"
    foreign = find_salary({**row, "currency": "USD", "interval": "yearly", "min_amount": 60000.0, "max_amount": 80000.0})
    assert foreign.text == "USD 60,000 – 80,000 / tahun"
    assert foreign.monthly_idr is None


@pytest.mark.parametrize("location, name, umk", [
    ("Jakarta, JW, Indonesia", "Jakarta", 5_729_876),
    ("South Jakarta, Jakarta, Indonesia", "Jakarta", 5_729_876),
    ("Bekasi, JW, Indonesia", "Kota Bekasi", 5_999_443),
    ("Bekasi Regency, West Java, Indonesia", "Kabupaten Bekasi", 5_938_885),
])
def test_umk_by_location(location, name, umk):
    assert find_umk(location) == {"name": name, "umk": umk}


@pytest.mark.parametrize("location, name", [
    ("Karangasem, Bali", "Kabupaten Karang Asem"), ("Gunungkidul, Yogyakarta", "Kabupaten Gunung Kidul"),
    ("South Tangerang, Banten, Indonesia", "Kota Tangerang Selatan"), ("West Bandung Regency, West Java", "Kabupaten Bandung Barat"),
])
def test_other_spellings_of_a_place(location, name):
    assert find_umk(location)["name"] == name


def test_the_new_minimum_wage_starts_on_1_january(monkeypatch):
    assert (salary.umk_year(), find_umk("Bekasi")["umk"]) == (2026, 5_999_443)
    monkeypatch.setattr(salary, "today", lambda: date(2027, 1, 1))
    assert (salary.umk_year(), find_umk("Bekasi")["umk"], find_umk("Jakarta")["umk"]) == (2027, 6_480_058, 6_136_941)
    # Not in the 2027 file yet: no comparison is better than one with last year's wage.
    assert find_umk("Medan") is None
    monkeypatch.setattr(salary, "today", lambda: date(2028, 1, 1))
    assert salary.umk_year() == 2028 and find_umk("Bekasi") is None


def test_the_2027_file_has_known_places_and_no_wage_went_down():
    read = lambda year: {(r["name"], r["tier"]): int(r["umk"]) for r in csv.DictReader(Path(salary.__file__).with_name(f"umk_{year}.csv").open(encoding="utf-8"))}
    old, new = read(2026), read(2027)
    assert len(new) == 130 and set(new) <= set(old)
    assert all(1.03 < new[place] / old[place] < 1.45 for place in new)


def test_unknown_location_has_no_umk():
    for location in ("West Java, Indonesia", "Remote", "", None):
        assert find_umk(location) is None


# The minimum wage in Jakarta for 2026 is Rp 5,729,876.
@pytest.mark.parametrize("row, expected", [
    ({"description": "Gaji 4-5 juta"}, "Di bawah UMK"),
    ({"description": "Gaji 8-9 juta"}, "Di atas UMK"),
    ({"description": "Gaji 5-9 juta"}, "Mulai di bawah UMK"),
    ({"description": "Gaji Rp 5.729.876"}, "Setara UMK"),
    ({"min_amount": 4_000_000, "currency": "IDR", "interval": "monthly"}, "Mulai di bawah UMK"),
    ({"min_amount": 8_000_000, "currency": "IDR", "interval": "monthly"}, "Di atas UMK"),
    ({"max_amount": 5_000_000, "currency": "IDR", "interval": "monthly"}, "Di bawah UMK"),
    ({"max_amount": 9_000_000, "currency": "IDR", "interval": "monthly"}, ""),
])
def test_umk_comparison(row, expected):
    assert compare_with_umk(find_salary(row), "Jakarta") == expected


def test_no_salary_has_no_umk_comparison():
    assert compare_with_umk(None, "Jakarta") == ""


@pytest.mark.parametrize("row, expected", [
    ({"title": "GIS Officer", "description": "Travel to remote villages for mapping."}, "Di lokasi"),
    ({"title": "Admin", "description": "This is not a remote position."}, "Di lokasi"),
    ({"title": "Admin", "description": "Bukan kerja remote."}, "Di lokasi"),
    ({"title": "Data Analyst (Remote)", "description": ""}, "Remote"),
    ({"title": "Writer", "description": "This is a fully remote role."}, "Remote"),
    ({"title": "Engineer", "description": "Hybrid working, 3 days in the office."}, "Hybrid"),
    ({"title": "Cloud Engineer", "description": "Manage hybrid cloud servers."}, "Di lokasi"),
    ({"title": "Engineer", "description": "", "is_remote": True}, "Remote"),
])
def test_work_type(row, expected):
    assert categorize_work_type(row) == expected


def test_job_links_keep_their_case():
    url = "https://Careers.Example.org/Jobs/AbC123?gh_jid=Q9Zt&utm_source=x"
    assert normalize_job_url(url) == "https://careers.example.org/Jobs/AbC123?gh_jid=Q9Zt"


def test_jobs_without_company_are_not_merged():
    jobs = pd.DataFrame([
        {"title": title, "job_url": f"https://x/{title}", "company": "", "location": "Jakarta"}
        for title in ("GIS Officer", "Driver", "Nurse")
    ])
    assert len(deduplicate_jobs(jobs)) == 3
    same_title = pd.DataFrame([{"title": "Admin", "job_url": f"https://x/{i}", "location": "Jakarta"} for i in range(2)])
    assert len(deduplicate_jobs(validate_jobs(same_title))) == 2


def test_two_levels_of_a_job_are_two_jobs():
    pair = lambda *titles: pd.DataFrame([{"title": t, "job_url": f"https://x/{i}", "company": "PT A", "location": "Jakarta"} for i, t in enumerate(titles)])
    assert len(deduplicate_jobs(pair("Software Engineer Level 1", "Software Engineer Level 2"))) == 2
    assert len(deduplicate_jobs(pair("Senior Software Engineer II", "Senior Software Engineer III"))) == 2
    assert len(deduplicate_jobs(pair("Marketing Communication Officer", "Marketing Communications Officer"))) == 1


def test_location_is_shortened_for_display():
    assert tidy_location("Bekasi, JW, Indonesia") == "Bekasi"
    assert tidy_location("Yogyakarta, Yogyakarta, Indonesia") == "Yogyakarta"
    assert tidy_location("Austin, TX") == "Austin, TX"
    assert tidy_location("Indonesia") == "Indonesia"
