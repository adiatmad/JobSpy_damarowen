"""The visitor's own job list. It lives in their session and in a CSV they keep.

Nothing is written to disk: the public app has no accounts, so a shared
database would show one visitor's applications to everyone else.
"""

from __future__ import annotations

import io
from urllib.parse import urlsplit

import pandas as pd

NEW = "Belum disimpan"
STATUSES = (NEW, "Disimpan", "Dilamar", "Wawancara", "Diterima", "Ditolak", "Dibatalkan")
COLUMNS = ("status", "title", "company", "location", "salary", "date_posted", "source", "job_url")
MAX_ROWS = 2000


def empty_list() -> pd.DataFrame:
    return pd.DataFrame(columns=list(COLUMNS), dtype="object")


def update_statuses(saved: pd.DataFrame, jobs: pd.DataFrame) -> pd.DataFrame:
    """Keep every job the visitor gave a status; drop those set back to NEW."""
    changed = jobs.reindex(columns=list(COLUMNS)).fillna("").astype(str)
    others = saved[~saved["job_url"].isin(changed["job_url"])]
    kept = changed[changed["status"] != NEW]
    return pd.concat([frame for frame in (kept, others) if not frame.empty] or [empty_list()], ignore_index=True)


def statuses_by_url(saved: pd.DataFrame) -> dict[str, str]:
    return dict(zip(saved["job_url"], saved["status"]))


def _spreadsheet_safe(value) -> str:
    """Stop Excel from running listing text that starts like a formula."""
    text = str(value)
    return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


def to_csv(frame: pd.DataFrame) -> bytes:
    return frame.fillna("").map(_spreadsheet_safe).to_csv(index=False).encode("utf-8-sig")


def from_csv(content: bytes) -> pd.DataFrame:
    """Read a list saved by this app. Raises ValueError with a message for the visitor."""
    try:
        frame = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, nrows=MAX_ROWS)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("File ini tidak bisa dibaca sebagai CSV.") from exc
    if not {"status", "title", "job_url"} <= set(frame.columns):
        raise ValueError("File ini bukan daftar dari Teman Cari Kerja.")
    frame = frame.reindex(columns=list(COLUMNS), fill_value="")
    frame = frame.map(lambda value: value[1:] if value[:1] == "'" and value[1:2] in {"=", "+", "-", "@"} else value)
    is_link = frame["job_url"].map(lambda url: urlsplit(url).scheme in {"http", "https"})
    frame = frame[is_link & frame["status"].isin(STATUSES[1:])]
    return frame.drop_duplicates("job_url").reset_index(drop=True)
