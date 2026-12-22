import pandas as pd
import pytest

from pipeline import categorize_work_type, deduplicate_jobs, normalize_job_url, tidy_location
from salary import compare_with_umk, find_salary, find_umk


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
])
def test_other_amounts_are_not_a_salary(text):
    assert find_salary({"description": text}) is None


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


def test_location_is_shortened_for_display():
    assert tidy_location("Bekasi, JW, Indonesia") == "Bekasi"
    assert tidy_location("Yogyakarta, Yogyakarta, Indonesia") == "Yogyakarta"
    assert tidy_location("Austin, TX") == "Austin, TX"
    assert tidy_location("Indonesia") == "Indonesia"
