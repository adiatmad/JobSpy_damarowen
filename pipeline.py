"""Framework-agnostic normalization, freshness, deduplication and enrichment."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pandas as pd
from rapidfuzz import fuzz

from salary import NO_SALARY, compare_with_umk, find_salary, find_umk, format_rupiah

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "ref", "referrer", "trk", "trackingid"}
_COMMON_COMPANY_WORDS = {"pt", "tbk", "inc", "ltd", "llc", "corp", "corporation", "co", "company"}
NO_COMPANY = "Perusahaan Tidak Disebutkan"
_KNOWN_CITIES = ("jakarta", "surabaya", "bandung", "medan", "semarang", "yogyakarta", "tangerang", "bekasi", "depok", "bogor")


def normalize_job_url(value: str) -> str:
    """Remove tracking noise. Path and query keep their case: some sites need it."""
    if not value or pd.isna(value):
        return ""
    raw = str(value).strip()
    try:
        parts = urlsplit(raw)
        if not parts.scheme or not parts.netloc:
            return raw.rstrip("/")
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in _TRACKING_PARAMS]
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(query), ""))
    except ValueError:
        return raw.rstrip("/")


def _fingerprint_text(value: str, *, company: bool = False) -> str:
    text = str(value or "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens = [token for token in text.split() if token and (not company or token not in _COMMON_COMPANY_WORDS)]
    return " ".join(tokens)


def _canonical_location(value: str) -> str:
    text = _fingerprint_text(value)
    for city in _KNOWN_CITIES:
        if city in text.split():
            return city
    if "remote" in text:
        return "remote"
    return text


def job_fingerprint(row) -> str:
    """Stable identity for conservative repost detection across different URLs."""
    title = _fingerprint_text(row.get("title", ""))
    company = _fingerprint_text(row.get("company", ""), company=True)
    location = _canonical_location(row.get("location", ""))
    # Two employers that both leave their name out are not the same employer.
    if not title or not company or row.get("company") == NO_COMPANY:
        return ""
    return "|".join((title, company, location))


def _parse_posted_dates(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    raw = series.astype(str).str.strip()
    parsed = pd.to_datetime(raw, errors="coerce", utc=True, format="mixed")
    date_only = raw.str.fullmatch(r"\d{4}-\d{2}-\d{2}").fillna(False)
    effective = parsed.copy()
    effective.loc[date_only & parsed.notna()] += pd.Timedelta("1D") - pd.Timedelta("1us")
    age_hours = (pd.Timestamp.now(tz="UTC") - effective).dt.total_seconds() / 3600
    return parsed, age_hours.where(age_hours.notna(), pd.NA).clip(lower=0)


def validate_jobs(df: pd.DataFrame, hours_old: int = 0, *, include_unknown_dates: bool = False) -> pd.DataFrame:
    if df is None or df.empty or "title" not in df.columns or "job_url" not in df.columns:
        return pd.DataFrame()
    valid_df = df.dropna(subset=["title", "job_url"]).copy()
    valid_df["title"] = valid_df["title"].astype(str).str.strip()
    valid_df["job_url"] = valid_df["job_url"].map(normalize_job_url)
    valid_df = valid_df[(valid_df["title"] != "") & (valid_df["job_url"] != "")]
    if "company" not in valid_df.columns:
        valid_df["company"] = NO_COMPANY
    valid_df["company"] = valid_df["company"].fillna(NO_COMPANY).astype(str).str.strip()
    if "location" not in valid_df.columns:
        valid_df["location"] = ""
    valid_df["location"] = valid_df["location"].fillna("").astype(str).str.strip()
    if "date_posted" in valid_df.columns:
        parsed, age_hours = _parse_posted_dates(valid_df["date_posted"])
        valid_df["date_posted"] = parsed.dt.strftime("%Y-%m-%d").fillna("Unknown")
        valid_df["posted_age_hours"] = age_hours
    else:
        valid_df["date_posted"], valid_df["posted_age_hours"] = "Unknown", pd.NA
    if hours_old and hours_old > 0:
        known = valid_df["posted_age_hours"].notna()
        fresh = known & (valid_df["posted_age_hours"] <= int(hours_old))
        if include_unknown_dates:
            fresh |= ~known
        valid_df = valid_df[fresh].copy()
    return valid_df.reset_index(drop=True)


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def _levels(title: str) -> list[str]:
    """The numbers in a title: "Engineer 1" and "Engineer 2" are two jobs."""
    return re.findall(r"\d+|\b[ivx]+\b", title)


def _job_key(row) -> str:
    return job_fingerprint(row)


def _location_key(row) -> str:
    return _canonical_location(row.get("location", ""))


def deduplicate_jobs(df: pd.DataFrame, threshold: int = 95) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame() if df is None else df.copy()
    kept, seen_urls, seen_keys, retained = [], set(), set(), []
    for _, row in df.iterrows():
        url = normalize_job_url(row.get("job_url", ""))
        key = _job_key(row)
        title, company, location = _clean_text(row.get("title", "")), _clean_text(row.get("company", "")), _location_key(row)
        if not url or url in seen_urls or (key and key in seen_keys):
            continue
        duplicate = False
        for previous_title, previous_company, previous_location in retained:
            if company != previous_company or company == NO_COMPANY.lower() or fuzz.ratio(title, previous_title) < threshold:
                continue
            if _levels(title) != _levels(previous_title):
                continue
            if location and previous_location and fuzz.ratio(location, previous_location) < 85:
                continue
            if not location or not previous_location:
                continue
            duplicate = True
            break
        if duplicate:
            continue
        kept.append(row)
        seen_urls.add(url)
        seen_keys.add(key)
        retained.append((title, company, location))
    result = pd.DataFrame(kept).reset_index(drop=True)
    if not result.empty:
        result["job_url"] = result["job_url"].map(normalize_job_url)
    return result


_NEGATION = r"(?<!not )(?<!not a )(?<!no )(?<!non-)(?<!bukan )(?<!tidak )(?<!tidak bisa )"
_REMOTE_LABEL = re.compile(rf"{_NEGATION}\b(?:remote|wfh|work from home|kerja dari rumah)\b", re.IGNORECASE)
_REMOTE_TEXT = re.compile(
    rf"{_NEGATION}\b(?:wfh|work from home|kerja dari rumah|bekerja dari rumah|kerja remote|(?:fully|100%) remote"
    r"|remote (?:work|working|job|role|position|first|setup))\b",
    re.IGNORECASE,
)
_HYBRID_LABEL = re.compile(r"\bhybrid\b", re.IGNORECASE)
_HYBRID_TEXT = re.compile(
    r"\b(?:kerja hybrid|hybrid (?:work|working|job|role|position|setup|arrangement|schedule))\b|\bwfo ?/ ?wfh\b",
    re.IGNORECASE,
)


def categorize_work_type(row) -> str:
    """Classify only on clear wording: "remote villages" is not a remote job."""
    label = f"{row.get('title', '')} {row.get('location', '')} {row.get('work_from_home_type', '')}"
    description = str(row.get("description", ""))
    if _HYBRID_LABEL.search(label) or _HYBRID_TEXT.search(description):
        return "Hybrid"
    if str(row.get("is_remote")) == "True" or _REMOTE_LABEL.search(label) or _REMOTE_TEXT.search(description):
        return "Remote"
    return "Di lokasi"


def tidy_location(value: str) -> str:
    """Shorten "South Jakarta, Jakarta, Indonesia" or "Bekasi, JW, Indonesia" for display."""
    parts = [part.strip() for part in str(value or "").split(",")]
    if len(parts) > 1 and parts[-1].lower() == "indonesia":
        parts = [part for part in parts[:-1] if not re.fullmatch(r"[A-Z]{2}", part)]
    return ", ".join(dict.fromkeys(part for part in parts if part))


def process_job_data(df: pd.DataFrame) -> pd.DataFrame:
    """Add work type, salary and minimum-wage context for display."""
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.copy()
    if "Work Type" not in df.columns:
        df["Work Type"] = df.apply(categorize_work_type, axis=1)
    salaries = [find_salary(row) for _, row in df.iterrows()]
    locations = df["location"] if "location" in df.columns else [""] * len(df)
    regions = [find_umk(location) for location in locations]
    df["salary"] = [salary.text if salary else NO_SALARY for salary in salaries]
    df["salary_monthly"] = [salary.monthly_idr if salary else None for salary in salaries]
    df["umk"] = [f"{region['name']}: {format_rupiah(region['umk'])}" if region else "" for region in regions]
    df["umk_check"] = [compare_with_umk(salary, location) for salary, location in zip(salaries, locations)]
    if "location" in df.columns:
        df["location"] = df["location"].map(tidy_location)
    return df
