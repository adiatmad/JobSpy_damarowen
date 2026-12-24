"""Read salaries from job listings and compare them with the official minimum wage."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import pandas as pd

NO_SALARY = "Tidak disebut"

_NUMBER = r"\d+(?:[.,]\d+)*"
# People also write "Rp 4.500.000,- s/d" and "Rp 5.000.000/bulan -".
_PER_MONTH = r"(?:\s*(?:/|per)\s*(?:bulan|bln|month))?"
_DASH = rf"(?:,-+)?{_PER_MONTH}\s*(?:-|–|—|~|sampai(?: dengan)?|hingga|s\.?\s?/?\s?d\.?|to)\s*"
_MILLION = r"\s*(?:juta|jt)\b"
_RUPIAH = r"(?:rp|idr)\.?\s*"
_RANGE_MILLION = re.compile(rf"({_NUMBER})(?:{_MILLION})?{_DASH}(?:{_RUPIAH})?({_NUMBER}){_MILLION}", re.IGNORECASE)
_ONE_MILLION = re.compile(rf"({_NUMBER}){_MILLION}", re.IGNORECASE)
_RANGE_RUPIAH = re.compile(rf"{_RUPIAH}({_NUMBER}){_DASH}(?:{_RUPIAH})?({_NUMBER})", re.IGNORECASE)
_ONE_RUPIAH = re.compile(rf"{_RUPIAH}({_NUMBER})", re.IGNORECASE)
_SALARY_WORD = re.compile(
    r"gaji|salary|upah|penghasilan|pendapatan|income|take home|\bthp\b|kompensasi|compensation|remunerasi|honor",
    re.IGNORECASE,
)
_EXTRA_WORD = re.compile(
    r"bonus|komisi|commission|tunjangan|allowance|insentif|incentive|denda|omz?s?et|turnover|revenue|target|modal|investasi"
    r"|anggaran|budget|pinjaman|nilai proyek", re.IGNORECASE,
)
# "2-3 juta pelanggan" counts people, not money.
_COUNTED = re.compile(r"\s*(?:pelanggan|pengguna|orang|user|customer|member|anggota|pengikut|follower|unduhan|transaksi|produk|unit)", re.IGNORECASE)
_OTHER_PERIOD = re.compile(r"(?:,-+)?\s*(?:/|per|se)\s*(hari|day|minggu|week|jam|hour|shift|proyek|project)\b", re.IGNORECASE)
_PERIOD_NAMES = {"day": "hari", "week": "minggu", "hour": "jam", "project": "proyek"}
_AT_LEAST = re.compile(r"(?:mulai(?: dari)?|minimal|starting from|from)\s*$", re.IGNORECASE)
_AT_MOST = re.compile(r"(?:hingga|sampai(?: dengan)?|maksimal|up to)\s*$", re.IGNORECASE)
_YEARLY = re.compile(r"per annum|per year|annual|a year|per tahun|setahun|/ ?(?:year|tahun)", re.IGNORECASE)
# Above this, a figure with "per year" next to it is a yearly salary. Below it, those words may be about something else.
_YEARLY_FROM = 100_000_000
# Outside this range a figure is a turnover, a bonus or a typo, not a monthly salary.
_PLAUSIBLE_MONTHLY = (300_000, 300_000_000)


@dataclass(frozen=True)
class Salary:
    """A salary as listed. ``monthly_idr`` is None when it cannot be compared with UMK."""

    text: str
    monthly_idr: float | None
    # The ends of the listed range; None when the listing does not name that end.
    lowest: float | None = None
    highest: float | None = None


def today() -> date:
    return datetime.now(timezone(timedelta(hours=7))).date()


def umk_year() -> int:
    """A new minimum wage starts on 1 January."""
    return today().year


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not pd.isna(value) and value > 0


def _parse_rupiah(text: str) -> float:
    """Read 5.000.000, 5,000,000 or 5.000.000,00 as five million."""
    without_cents = re.sub(r"(?<=\d{3})[.,]\d{2}$", "", text)
    return float(re.sub(r"[.,]", "", without_cents))


def _parse_million(text: str) -> float:
    """Read 5,5 and 5.5 as five and a half million."""
    return float(text.replace(",", ".")) * 1_000_000 if text.count(",") + text.count(".") <= 1 else 0


def format_rupiah(amount: float) -> str:
    if amount >= 1_000_000:
        return f"Rp {amount / 1_000_000:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " juta"
    return f"Rp {amount:,.0f}".replace(",", ".")


def _from_amounts(low: float, high: float) -> Salary:
    text = format_rupiah(low) if low == high else f"{format_rupiah(low)} – {format_rupiah(high)}"
    return Salary(text, (low + high) / 2, low, high)


def _open_ended(low: float | None, high: float | None) -> Salary:
    """A listing that names only one end."""
    amount = high if low is None else low
    return Salary(("Hingga " if low is None else "Mulai ") + format_rupiah(amount), amount, low, high)


def _from_description(description) -> Salary | None:
    if not isinstance(description, str) or not description:
        return None
    for pattern, parse, needs_salary_word in (
        (_RANGE_MILLION, _parse_million, False),
        (_RANGE_RUPIAH, _parse_rupiah, False),
        (_ONE_MILLION, _parse_million, True),
        (_ONE_RUPIAH, _parse_rupiah, True),
    ):
        for match in pattern.finditer(description):
            amounts = sorted(parse(number) for number in match.groups())
            if not all(_PLAUSIBLE_MONTHLY[0] <= amount <= _PLAUSIBLE_MONTHLY[1] for amount in amounts):
                continue
            # The nearest word before the figure decides what it is: "gaji" or "bonus".
            before = description[max(0, match.start() - 60):match.start()]
            after = description[match.end():match.end() + 80]
            salary_at = max((word.start() for word in _SALARY_WORD.finditer(before)), default=-1)
            extra_at = max((word.start() for word in _EXTRA_WORD.finditer(before)), default=-1)
            # A single figure can be anything, so it needs a salary word.
            if extra_at > salary_at or (needs_salary_word and salary_at < 0) or _COUNTED.match(after):
                continue
            if period := _OTHER_PERIOD.match(after):
                unit = period[1].lower()
                return Salary(f"{_from_amounts(amounts[0], amounts[-1]).text} / {_PERIOD_NAMES.get(unit, unit)}", None)
            if amounts[0] >= _YEARLY_FROM and _YEARLY.search(before + after):
                amounts = [amount / 12 for amount in amounts]
            if len(amounts) == 1 and _AT_MOST.search(before):
                return _open_ended(None, amounts[0])
            if len(amounts) == 1 and _AT_LEAST.search(before):
                return _open_ended(amounts[0], None)
            return _from_amounts(amounts[0], amounts[-1])
    return None


def find_salary(row) -> Salary | None:
    """Prefer the job board's own salary fields; fall back to the description."""
    low, high = row.get("min_amount"), row.get("max_amount")
    low = low if _is_number(low) else None
    high = high if _is_number(high) else None
    if low is None and high is None:
        return _from_description(row.get("description"))

    currency = str(row.get("currency") or "").upper()
    interval = str(getattr(row.get("interval"), "value", row.get("interval")) or "").lower()
    if currency in {"", "IDR"} and interval in {"", "monthly", "yearly"}:
        months = 12 if interval == "yearly" else 1
        if low is not None and high is not None:
            return _from_amounts(low / months, high / months)
        return _open_ended(low and low / months, high and high / months)

    unit = {"hourly": "jam", "daily": "hari", "weekly": "minggu", "monthly": "bulan", "yearly": "tahun"}.get(interval)
    amounts = " – ".join(f"{amount:,.0f}" for amount in dict.fromkeys((low, high)) if amount is not None)
    return Salary(f"{currency} {amounts}".strip() + (f" / {unit}" if unit else ""), None)


@lru_cache(maxsize=2)
def _umk_table(year: int) -> dict[str, dict]:
    """Index by plain name without spaces. "Bandung" means the city; the regency needs "Kabupaten"."""
    path = Path(__file__).with_name(f"umk_{year}.csv")
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    table: dict[str, dict] = {}
    for row in sorted(rows, key=lambda item: item["tier"] == "kota"):
        plain = row["name"].removeprefix("Kota ").lower().replace(" ", "")
        entry = {"name": row["name"], "umk": int(row["umk"])}
        if row["tier"] == "kabupaten":
            entry["name"] = f"Kabupaten {row['name']}"
            table[f"kabupaten{plain}"] = entry
        else:
            table[f"kota{plain}"] = entry
        table[plain] = entry
    table["jakarta"] = {"name": "Jakarta", "umk": table["jakartaselatan"]["umk"]}
    table["solo"] = table["surakarta"]
    table["jogja"] = table["yogyakarta"]
    table["southtangerang"] = table["tangerangselatan"]
    table["kabupatenwestbandung"] = table["kabupatenbandungbarat"]
    return table


def find_umk(location) -> dict | None:
    """Return the minimum wage for a location, or None instead of a guess."""
    table = _umk_table(umk_year())
    if not table:
        return None
    for part in str(location or "").lower().split(","):
        part = re.sub(r"\s+", " ", part).strip()
        if re.search(r"\bjakarta\b", part):
            return table["jakarta"]
        part = re.sub(r"^kab\.?\s+", "kabupaten ", part)
        part = re.sub(r"^(.+) regency$", r"kabupaten \1", part)
        part = re.sub(r"^(.+) city$", r"\1", part).replace(" ", "")
        if part in table:
            return table[part]
    return None


def compare_with_umk(salary: Salary | None, location) -> str:
    """One short line for the job card; empty when the listing does not say enough to compare."""
    umk = find_umk(location)
    if not salary or salary.monthly_idr is None or not umk:
        return ""
    if salary.highest is not None and salary.highest < umk["umk"]:
        return "Di bawah UMK"
    if salary.lowest is None:
        return ""
    if salary.lowest < umk["umk"]:
        return "Mulai di bawah UMK"
    return "Setara UMK" if salary.lowest == salary.highest == umk["umk"] else "Di atas UMK"
