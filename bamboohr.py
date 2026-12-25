"""Jobs from company career pages on BambooHR, read from a public file that is refreshed every day.

BambooHR has no search across companies, and asking more than 10,000 career pages would take a visitor far
too long. Stapply reads them daily and publishes the result as CC0: https://github.com/kalil0321/ats-scrapers
"""

from __future__ import annotations

import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pandas as pd
import pyarrow.parquet as pq
import requests
from markdownify import markdownify

from intelligence import mentions_all
from pipeline import normalize_job_url

DATA_URL = "https://storage.stapply.ai/jobs/v1/bamboohr/jobs.parquet"
# The file was 59 MB in December 2026. The app has 1 GB of memory for all visitors.
MAX_BYTES = 200_000_000
SITE = "bamboohr"
# Each description is a request of its own.
MAX_DETAILS = 60

_COLUMNS = {
    "url": "job_url", "title": "title", "company": "company", "location": "location", "country_iso": "country",
    "workplace_type": "work_from_home_type", "is_remote": "is_remote", "posted_at": "date_posted",
    "salary_min": "min_amount", "salary_max": "max_amount", "salary_currency": "currency", "salary_period": "interval",
    "is_stale": "is_stale", "fetched_at": "fetched_at",
}
_INTERVALS = {"HOUR": "hourly", "DAY": "daily", "WEEK": "weekly", "MONTH": "monthly", "YEAR": "yearly"}
_WORK_TYPES = {"1": "remote", "2": "hybrid"}
_LINK = re.compile(r"(?:https?://)?([a-z0-9][a-z0-9-]*)\.bamboohr\.com(?:/(?:careers|jobs)/(\d+))?", re.IGNORECASE)
_NOT_COMPANIES = {"www", "app", "help", "api", "documentation", "partners"}
_JOB_URL = re.compile(r"https://[a-z0-9-]+\.bamboohr\.com/\S+", re.IGNORECASE)
# Some companies fill in a city or name the place in the title, but leave the country empty.
_INDONESIA = re.compile(
    r"\b(?:indonesia|jakarta|jabodetabek|bali|denpasar|badung|sanur|ubud|canggu|surabaya|bandung|medan|semarang"
    r"|yogyakarta|jogja(?:karta)?|sleman|surakarta|malang|sidoarjo|gresik|tangerang|bekasi|cikarang|karawang|depok|bogor"
    r"|batam|pekanbaru|palembang|padang|jambi|lampung|riau|aceh|sumat(?:ra|era)|(?:west|east|central) java|jawa"
    r"|kalimantan|balikpapan|samarinda|pontianak|banjarmasin|sulawesi|makassar|manado|palu|kendari|lombok|mataram"
    r"|kupang|labuan bajo|ambon|maluku|papua(?! new guinea)|jayapura)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class JobList:
    jobs: pd.DataFrame
    checked_on: str


def _is_in_indonesia(frame: pd.DataFrame) -> pd.Series:
    places = (frame["title"] + " | " + frame["location"]).str.contains(_INDONESIA)
    return (frame["country"] == "ID") | ((frame["country"] == "") & places)


def _descriptions(file, urls: list[str]) -> dict[str, str]:
    """Only for jobs in Indonesia: descriptions are most of the file and would not fit in memory."""
    table = pq.read_table(file, columns=["url", "description"], filters=[("url", "in", urls)])
    return dict(zip(table["url"].to_pylist(), table["description"].to_pylist()))


def read_jobs(file) -> JobList:
    frame = pq.read_table(file, columns=list(_COLUMNS)).to_pandas().rename(columns=_COLUMNS)
    checked_on = pd.to_datetime(frame.pop("fetched_at"), utc=True, errors="coerce").max()
    # A stale job was missing from the career page at the last check, so it is probably closed.
    frame = frame[(frame.pop("is_stale") != True) & frame["job_url"].astype(str).str.fullmatch(_JOB_URL)].copy()  # noqa: E712
    for column in ("title", "company", "location", "country", "work_from_home_type"):
        frame[column] = frame[column].fillna("").astype(str).str.strip()
    frame["interval"] = frame["interval"].map(_INTERVALS)
    frame["date_posted"] = pd.to_datetime(frame["date_posted"], utc=True, errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
    frame["in_indonesia"] = _is_in_indonesia(frame)
    frame.loc[frame["in_indonesia"] & (frame["location"] == ""), "location"] = "Indonesia"
    described = _descriptions(file, frame.loc[frame["in_indonesia"], "job_url"].tolist())
    frame["description"] = frame["job_url"].map(described).fillna("")
    frame["site"] = SITE
    # Two cards with the same link would stop the whole page.
    frame["job_url"] = frame["job_url"].map(normalize_job_url)
    frame = frame.drop_duplicates("job_url")
    return JobList(frame.reset_index(drop=True), "" if pd.isna(checked_on) else checked_on.strftime("%Y-%m-%d"))


def download_jobs() -> JobList:
    with requests.get(DATA_URL, stream=True, timeout=30) as response, tempfile.NamedTemporaryFile() as file:
        response.raise_for_status()
        size = 0
        for chunk in response.iter_content(1 << 20):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError("The BambooHR file is larger than expected")
            file.write(chunk)
        file.flush()
        file.seek(0)
        return read_jobs(file)


def parse_link(text: str) -> tuple[str, str] | None:
    """Return the company and, if the link is for one job, its number."""
    match = _LINK.search(text)
    if not match or match[1].lower() in _NOT_COMPANIES:
        return None
    return match[1].lower(), match[2] or ""


def _get(company: str, path: str) -> dict | list:
    response = requests.get(
        f"https://{company}.bamboohr.com/careers/{path}", headers={"Accept": "application/json"}, timeout=20, allow_redirects=False,
    )
    # An unknown company is sent to BambooHR's home page. A closed job is not found.
    if response.is_redirect or response.status_code == 404:
        raise LookupError(path)
    response.raise_for_status()
    return response.json()["result"]


def _place(opening: dict) -> str:
    """Companies fill in either of two forms, and some put a dot in a box they want to skip."""
    short, full = opening.get("location") or {}, opening.get("atsLocation") or {}
    parts = [
        short.get("city") or full.get("city"),
        short.get("state") or full.get("state") or full.get("province"),
        full.get("country") or short.get("addressCountry"),
    ]
    return ", ".join(dict.fromkeys(part.strip() for part in parts if part and part.strip(" .-")))


def _as_job(company: str, name: str, number: str, opening: dict) -> dict:
    pay = str(opening.get("compensation") or "").strip()
    text = markdownify(opening.get("description") or "").strip()
    return {
        "title": str(opening["jobOpeningName"]).strip(), "company": name, "location": _place(opening),
        "work_from_home_type": _WORK_TYPES.get(str(opening.get("locationType")), ""),
        "date_posted": opening.get("datePosted") or "", "description": f"Salary: {pay}\n\n{text}" if pay else text,
        "job_url": f"https://{company}.bamboohr.com/careers/{number}", "site": SITE,
    }


def read_company(company: str, number: str = "") -> JobList:
    """Read one company, or one job, straight from its career page. Raises LookupError if it is not there."""
    today = pd.Timestamp.now(tz="Asia/Jakarta").strftime("%Y-%m-%d")
    name = _get(company, "company-info").get("name") or company
    if number:
        return JobList(pd.DataFrame([_as_job(company, name, number, _get(company, f"{number}/detail")["jobOpening"])]), today)

    openings = _get(company, "list")

    def with_details(opening: dict) -> dict:
        try:
            return _get(company, f"{opening['id']}/detail")["jobOpening"]
        except (LookupError, TypeError, ValueError, requests.RequestException):
            return opening

    with ThreadPoolExecutor(5) as pool:
        detailed = list(pool.map(with_details, openings[:MAX_DETAILS])) + openings[MAX_DETAILS:]
    return JobList(pd.DataFrame([
        _as_job(company, name, opening["id"], detail) for opening, detail in zip(openings, detailed)
    ]), today)


def find_jobs(jobs: pd.DataFrame, term: str = "", location: str = "") -> pd.DataFrame:
    """Newest first. Every word of the search must be in the title, company or description."""
    place = location.strip()
    if place.lower() == "indonesia":
        jobs = jobs[jobs["in_indonesia"]]
    elif place:
        jobs = jobs[jobs["location"].str.contains(place, case=False, regex=False)]
    if term.strip():
        text = jobs["title"] + " " + jobs["company"] + " " + jobs["description"]
        jobs = jobs[text.map(lambda value: mentions_all(term, value)).astype(bool)]
    return jobs.sort_values("date_posted", ascending=False, kind="stable")
