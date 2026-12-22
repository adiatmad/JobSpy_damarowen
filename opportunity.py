"""Deterministic research-pack helpers inspired by evidence-first job hunting."""

from __future__ import annotations

import re
from typing import Mapping
from urllib.parse import quote_plus


def _text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key, "")
    if value is None:
        return ""
    return str(value).strip()


def _clean_query_part(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def build_research_queries(row: Mapping[str, object]) -> list[str]:
    """Build search queries; never claim that any query result is evidence."""
    title = _clean_query_part(_text(row, "title"))
    company = _clean_query_part(_text(row, "company"))
    location = _clean_query_part(_text(row, "location"))

    if not title and not company:
        return []

    queries: list[str] = []
    if company:
        queries.extend(
            [
                f'"{company}" careers jobs',
                f'"{company}" "{title}"' if title else f'"{company}" jobs',
                f'"{company}" news product customers',
            ]
        )
    if title and location:
        queries.append(f'"{title}" "{location}" hiring')
    elif title:
        queries.append(f'"{title}" hiring')
    return queries


def build_research_brief(row: Mapping[str, object]) -> str:
    """Render the listing's facts and the questions that still need an answer."""
    facts = [
        ("Posisi", "title"), ("Perusahaan", "company"), ("Lokasi", "location"), ("Cara kerja", "Work Type"),
        ("Diposting (tahun-bulan-tanggal)", "date_posted"), ("Gaji", "salary"), ("Upah minimum", "umk"),
        ("Sumber", "source"), ("Link", "job_url"),
    ]
    title = _text(row, "title") or "Posisi tidak disebut"
    company = _text(row, "company") or "Perusahaan tidak disebut"
    return "\n".join([
        f"# {title} — {company}",
        "",
        "> Catatan ini belum membuktikan bahwa lowongannya asli atau masih dibuka.",
        "",
        "## Yang tertulis di lowongan",
        *(f"- {label}: {_text(row, key) or 'Tidak disebut'}" for label, key in facts),
        "",
        "## Yang perlu dicek",
        "- Apakah lowongan ini masih ada di situs resmi perusahaan?",
        "- Apakah perusahaan merekrut langsung, atau lewat perantara?",
        "- Apakah kamu diminta membayar? Perusahaan yang benar tidak meminta uang.",
        "- Pengalamanmu yang mana yang paling cocok dengan kebutuhan mereka?",
        "",
        "## Pencarian yang bisa membantu",
        *(f"- `{query}`" for query in build_research_queries(row)),
        "",
        "## Catatan saya",
        "",
    ])


def build_google_research_links(row: Mapping[str, object]) -> list[tuple[str, str]]:
    """Return named Google links for manual research."""
    names = ("Halaman karier", "Posisi ini", "Berita dan produk", "Lowongan serupa")
    queries = build_research_queries(row)
    if len(queries) < len(names):
        names = queries
    return [(name, f"https://www.google.com/search?q={quote_plus(query)}") for name, query in zip(names, queries)]
