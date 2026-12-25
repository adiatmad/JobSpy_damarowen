"""Explainable, deterministic job-ranking heuristics."""

from __future__ import annotations

import re

import pandas as pd

BROAD_LOCATIONS = {"indonesia", "indonesian", "id"}
LOCATION_STOPWORDS = {"area", "city", "kota", "kabupaten", "province", "provinsi", "indonesia"}
KNOWN_CITIES = (
    "jakarta", "surabaya", "bandung", "medan", "semarang", "yogyakarta",
    "tangerang", "bekasi", "depok", "bogor", "makassar", "palembang",
    "batam", "pekanbaru", "malang", "denpasar", "balikpapan", "samarinda",
    "banda aceh", "banjarmasin", "pontianak", "manado", "padang", "jambi",
    "bandar lampung", "mataram", "kupang", "solo", "surakarta",
)


# Job titles in Indonesia mix both languages, so these words count as the same.
SAME_MEANING = (
    {"admin", "administrasi", "administration", "administrator", "administrative"},
    {"accounting", "accountant", "akuntansi", "akuntan"},
    {"developer", "programmer", "pengembang"},
    {"driver", "sopir", "supir", "pengemudi"},
    {"engineer", "insinyur"},
    {"finance", "keuangan"},
    {"gis", "geospatial", "geospasial"},
    {"intern", "internship", "magang"},
    {"marketing", "pemasaran"},
    {"nurse", "perawat"},
    {"sales", "penjualan"},
    {"teacher", "guru", "pengajar"},
    {"warehouse", "gudang"},
)


def _matching_words(wanted: set[str], found: set[str]) -> int:
    """Count wanted words that appear in the text, in either language."""
    return sum(
        any(word in found for word in next((group for group in SAME_MEANING if token in group), {token}))
        for token in wanted
    )


def _tokens(value: str) -> set[str]:
    # A dot or dash at the end belongs to the sentence. The ones in "node.js" and ".net" belong to the word.
    return {
        token
        for token in (part.lstrip("-").rstrip(".-") for part in re.findall(r"[a-z0-9+#.-]+", str(value).lower()))
        if len(token) > 1 and token not in LOCATION_STOPWORDS
    }


def mentions_all(search_term: str, text: str) -> bool:
    """True when every searched word is in the text, in Indonesian or English."""
    wanted = _tokens(search_term)
    return _matching_words(wanted, _tokens(text)) == len(wanted)


def _canonical_city(value: str) -> str | None:
    """Extract a known Indonesian city without treating shared region words as a match."""
    text = re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()
    for city in sorted(KNOWN_CITIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(city)}\b", text):
            if city == "surakarta" and "solo" in text.split():
                return "solo"
            return "solo" if city == "surakarta" else city
    return None


def _location_matches(requested: str, actual: str) -> tuple[bool, bool]:
    """Return (matches, explicit_mismatch), preferring city identity over token overlap."""
    requested_raw = str(requested or "").lower().strip()
    actual_raw = str(actual or "").lower().strip()
    if not requested_raw:
        return False, False
    if any(re.search(rf"\b{re.escape(item)}\b", requested_raw) for item in BROAD_LOCATIONS):
        return True, False
    if not actual_raw:
        return False, False

    requested_city = _canonical_city(requested_raw)
    actual_city = _canonical_city(actual_raw)
    if requested_city and actual_city:
        return (True, False) if requested_city == actual_city else (False, True)
    if requested_city and not actual_city:
        return False, False

    requested_tokens = _tokens(requested_raw)
    actual_tokens = _tokens(actual_raw)
    if not requested_tokens or not actual_tokens:
        return False, False
    if requested_tokens <= actual_tokens:
        return True, False
    if requested_tokens & actual_tokens:
        return True, False
    return False, True


def _freshness_points(age_hours) -> tuple[int, str | None]:
    if pd.isna(age_hours):
        return 0, None
    age = float(age_hours)
    if age <= 24:
        return 10, "diposting dalam 24 jam"
    if age <= 72:
        return 7, "diposting dalam 3 hari"
    if age <= 168:
        return 3, "diposting dalam 7 hari"
    return 0, None


def _relevance(title_hits: int, description_hits: int, query_tokens: set[str]) -> tuple[str, int, str | None]:
    if not query_tokens:
        return "Unknown", 0, None
    coverage = title_hits / len(query_tokens)
    if title_hits == len(query_tokens):
        return "Strong", 55, "semua kata kunci ada di judul"
    if title_hits > 0:
        return "Partial", max(20, int(coverage * 55)), "sebagian kata kunci ada di judul"
    if description_hits > 0:
        return "Weak", min(15, int((description_hits / len(query_tokens)) * 15)), "kata kunci hanya ada di deskripsi"
    return "Weak", 0, None


def score_jobs(df: pd.DataFrame, search_term: str, location: str = "") -> pd.DataFrame:
    """Rank jobs only from evidence in the query/result; no history-based scoring."""
    if df is None or df.empty:
        return pd.DataFrame() if df is None else df.copy()
    result = df.copy()
    query_tokens = _tokens(search_term)
    scores, reasons, relevance_labels, location_labels = [], [], [], []

    for _, row in result.iterrows():
        title_tokens = _tokens(row.get("title", ""))
        description_tokens = _tokens(row.get("description", ""))
        location_match, location_mismatch = _location_matches(location, row.get("location", ""))
        freshness, freshness_reason = _freshness_points(row.get("posted_age_hours", pd.NA))
        title_hits = _matching_words(query_tokens, title_tokens)
        description_hits = _matching_words(query_tokens, description_tokens)
        relevance, relevance_points, relevance_reason = _relevance(title_hits, description_hits, query_tokens)
        score = relevance_points
        why = []
        if relevance_reason:
            why.append(relevance_reason)
        if title_hits == 0 and description_hits == 0 and query_tokens:
            score = min(score, 30)
        if location_match:
            score += 20
            why.append("lokasi cocok")
            location_labels.append("Match")
        elif location_mismatch:
            score -= 25
            why.append("lokasi berbeda")
            location_labels.append("Mismatch")
        elif location and not str(row.get("location", "")).strip():
            why.append("lokasi tidak diketahui")
            location_labels.append("Unknown")
        else:
            location_labels.append("Unknown")
        score += freshness
        if freshness_reason:
            why.append(freshness_reason)
        elif str(row.get("date_posted", "Unknown")) == "Unknown":
            why.append("tanggal tidak diketahui")
        if str(row.get("Work Type", "")).lower() == "remote":
            why.append("remote")

        scores.append(max(0, min(100, score)))
        reasons.append("; ".join(why) if why else "kata kunci tidak ditemukan")
        relevance_labels.append(relevance)

    result["Match Score"] = scores
    result["Relevance"] = relevance_labels
    result["Why Match"] = reasons
    result["Location Match"] = location_labels

    # Unit callers and discovery sources may omit date_posted. Sort only on
    # evidence fields that are actually present instead of requiring a schema
    # that the scoring function itself does not need.
    sort_by = [column for column in ("Match Score", "posted_age_hours", "date_posted") if column in result.columns]
    ascending = [False if column == "Match Score" else True if column == "posted_age_hours" else False for column in sort_by]
    return result.sort_values(sort_by, ascending=ascending, na_position="last").reset_index(drop=True)
