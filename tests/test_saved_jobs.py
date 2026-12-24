"""The visitor's list must survive a trip through Excel."""
import pandas as pd
import pytest

import saved_jobs

JOB = {"status": "Dilamar", "title": "Guru é", "company": "Sekolah A, B", "location": "Jakarta", "salary": "Rp 5 juta",
       "date_posted": "2026-12-01", "source": "Indeed", "job_url": "https://x.id/1"}
SAVED = saved_jobs.update_statuses(saved_jobs.empty_list(), pd.DataFrame([JOB]))


# Excel in Indonesian separates with a semicolon, and "CSV" without UTF-8 means cp1252.
@pytest.mark.parametrize("separator, encoding", [(",", "utf-8-sig"), (";", "utf-8-sig"), (";", "cp1252"), ("\t", "utf-8-sig"), (",", "cp1252")])
def test_a_list_saved_in_excel_opens_again(separator, encoding):
    content = SAVED.to_csv(index=False, sep=separator).encode(encoding)
    assert saved_jobs.from_csv(content).to_dict("records") == [JOB]


def test_the_date_that_indonesian_excel_writes():
    content = SAVED.assign(date_posted="01/12/2026").to_csv(index=False, sep=";").encode()
    assert saved_jobs.from_csv(content)["date_posted"].tolist() == ["2026-12-01"]


def test_other_files_are_refused():
    for content in (b"", b"a;b\n1;2\n", b"\x00\x01\x02"):
        with pytest.raises(ValueError):
            saved_jobs.from_csv(content)
