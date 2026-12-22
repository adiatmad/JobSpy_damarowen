"""Framework-agnostic JobSpy source adapter with bounded retries."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import dataclass

import pandas as pd
from jobspy import scrape_jobs

from utils import is_permanent_block

SUPPORTED_SITES = (
    "indeed",
    "linkedin",
    "seek",
    "glassdoor",
    "zip_recruiter",
    "bayt",
    "naukri",
    "bdjobs",
    "hellowork",
)
# Boards that list jobs in Indonesia. The others are for searches abroad.
INDONESIA_SITES = ("indeed", "linkedin", "seek")
DEFAULT_SITES = ("indeed", "linkedin")

SOURCE_LABELS = {
    "indeed": "Indeed",
    "linkedin": "LinkedIn",
    "seek": "JobStreet / SEEK",
    "glassdoor": "Glassdoor",
    "zip_recruiter": "ZipRecruiter (AS & Kanada)",
    "bayt": "Bayt (Timur Tengah)",
    "naukri": "Naukri (India)",
    "bdjobs": "BDJobs (Bangladesh)",
    "hellowork": "HelloWork (Prancis)",
}

SOURCE_HELP = {
    "indeed": "Cepat, dan sering mencantumkan gaji.",
    "linkedin": "Banyak lowongan, tetapi kadang membatasi pencarian. Deskripsi hanya ada di halaman aslinya.",
    "seek": "Memblokir server cloud saat diuji pada 22 Desember 2026. Bisa dicoba dengan proxy atau di komputer sendiri.",
    "glassdoor": "Hanya untuk beberapa negara. Indonesia tidak didukung.",
    "zip_recruiter": "Hanya lowongan di Amerika Serikat dan Kanada.",
    "bayt": "Fokus Timur Tengah dan Afrika Utara.",
    "naukri": "Fokus India.",
    "bdjobs": "Fokus Bangladesh.",
    "hellowork": "Fokus Prancis.",
}

MAX_RETRIES = 2
RETRY_DELAY_SECONDS = 3
PER_SITE_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class ScrapeResult:
    dataframe: pd.DataFrame | None
    error: str | None
    attempts: int


def build_kwargs_for_site(
    site: str,
    search_term: str,
    location: str,
    country_indeed: str,
    results_wanted: int,
    hours_old: int,
    proxy: str = None,
) -> dict:
    """Build JobSpy arguments without any UI/framework dependency."""
    kwargs = dict(site_name=[site], results_wanted=results_wanted, verbose=0)
    if location and location.strip():
        kwargs["location"] = location.strip()
    if site in ("indeed", "glassdoor", "seek"):
        kwargs["country_indeed"] = country_indeed
    if hours_old and hours_old > 0:
        kwargs["hours_old"] = int(hours_old)
    if search_term and search_term.strip():
        kwargs["search_term"] = search_term.strip()
    if proxy and proxy.strip():
        kwargs["proxies"] = [proxy.strip()]
    return kwargs


def scrape_one_site_detailed(
    site: str,
    search_term: str,
    location: str,
    country_indeed: str,
    results_wanted: int,
    hours_old: int,
    proxy: str = None,
) -> ScrapeResult:
    """Scrape one source and return the real number of attempts.

    A timed-out thread cannot be force-killed safely in CPython. Therefore a
    timeout is treated as a terminal attempt rather than starting another
    potentially overlapping network request. Ordinary transient errors may retry.
    """
    last_error = None
    kwargs = build_kwargs_for_site(
        site, search_term, location, country_indeed, results_wanted, hours_old, proxy
    )

    for attempt in range(1, MAX_RETRIES + 1):
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(scrape_jobs, **kwargs)
        try:
            df = future.result(timeout=PER_SITE_TIMEOUT_SECONDS)
            executor.shutdown(wait=False, cancel_futures=False)
            # JobSpy 1.2+ never raises for a blocked board. It reports the reason here.
            last_error = (df.attrs.get("errors") or {}).get(site)
            if not last_error or not df.empty:
                return ScrapeResult(df, last_error, attempt)
            if is_permanent_block(last_error):
                return ScrapeResult(None, last_error, attempt)
        except FutureTimeoutError:
            last_error = f"waktu habis ({PER_SITE_TIMEOUT_SECONDS} detik)"
            executor.shutdown(wait=False, cancel_futures=True)
            return ScrapeResult(None, last_error, attempt)
        except Exception as exc:
            last_error = str(exc)
            executor.shutdown(wait=False, cancel_futures=True)
            if is_permanent_block(last_error):
                return ScrapeResult(None, last_error, attempt)

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_DELAY_SECONDS)

    return ScrapeResult(None, last_error, MAX_RETRIES if last_error else 0)
