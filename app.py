"""Teman Cari Kerja: Streamlit screen. Search logic lives in the other modules."""

import re
from datetime import datetime
from urllib.parse import urlencode

import pandas as pd
import streamlit as st
from jobspy.model import Country

import bamboohr
import saved_jobs
from guide import render_search_guide
from intelligence import score_jobs
from opportunity import build_google_research_links, build_research_brief
from pipeline import categorize_work_type, deduplicate_jobs, process_job_data, validate_jobs
from salary import NO_SALARY, umk_year
from scraper import DEFAULT_SITES, INDONESIA_SITES, SOURCE_HELP, SOURCE_LABELS, SUPPORTED_SITES
from search_engine import SearchRun, search_sources
from utils import build_google_career_search_term, build_manual_search_links, glassdoor_supports_country, inject_custom_css, render_verse

AGE_OPTIONS = {"24 jam": 24, "3 hari": 72, "7 hari": 168, "14 hari": 336, "30 hari": 720, "Kapan saja": 0}
MATCH_LABELS = {"Strong": "Tinggi", "Partial": "Sedang", "Weak": "Rendah", "Unknown": "Rendah"}
PAGE_SIZE = 10
UMK_COLORS = {"Di atas UMK": "green", "Mulai di bawah UMK": "orange", "Di bawah UMK": "orange"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
# Each option names the column to sort by. Results already arrive with the best match first.
SORT_OPTIONS = {"Paling cocok": None, "Terbaru": "date_posted", "Gaji tertinggi": "salary_monthly"}
EXPORT_COLUMNS = [
    "status", "title", "company", "location", "Work Type", "salary", "umk", "umk_check",
    "date_posted", "match", "source", "job_url", "description",
]
COMPANY_EXPORT_COLUMNS = [column for column in EXPORT_COLUMNS if column not in {"status", "match"}]
COMPANY_TAB = "Karier perusahaan"
MAX_COMPANY_JOBS = 300
WORK_TYPES = ["Di lokasi", "Hybrid", "Remote"]
SOURCE_PROBLEMS = {
    "PARTIAL": "terhenti sebelum selesai, jadi hasilnya mungkin belum lengkap",
    "BLOCKED": "menolak permintaan dari server ini",
    "RATE_LIMITED": "sedang membatasi pencarian. Coba lagi beberapa menit lagi",
    "TIMEOUT": "terlalu lama menjawab",
}

st.set_page_config(page_title="Teman Cari Kerja", page_icon="🔎", layout="wide", initial_sidebar_state="collapsed")
inject_custom_css()

state = st.session_state
state.setdefault("jobs", pd.DataFrame())
state.setdefault("search", None)
state.setdefault("saved", saved_jobs.empty_list())
state.setdefault("shown", PAGE_SIZE)
state.setdefault("company_search", None)
state.setdefault("company_location", "Indonesia")
state.setdefault("company_shown", PAGE_SIZE)


class IncompleteSearch(Exception):
    """Carries a search with a failed board past the cache, so trying again really tries again."""

    def __init__(self, run: SearchRun):
        super().__init__("A job board failed")
        self.run = run


@st.cache_data(ttl="15m", max_entries=50, show_spinner=False)
def complete_search(sites: tuple[str, ...], **settings) -> SearchRun:
    """Reuse the same public search for a while: asking a board less often avoids being blocked."""
    run = search_sources(list(sites), **settings)
    if any(item.status not in {"SUCCESS", "EMPTY"} for item in run.sources):
        raise IncompleteSearch(run)
    return run


def find_jobs(settings: dict) -> SearchRun:
    options = {
        "search_term": settings["term"], "location": settings["location"], "country_indeed": settings["country"],
        "results_wanted": settings["results_wanted"], "hours_old": settings["hours_old"],
    }
    if settings["proxy"].strip():
        # A proxy can hold a password, so it must not become part of a cache.
        return search_sources(settings["sites"], proxy=settings["proxy"], **options)
    try:
        return complete_search(tuple(settings["sites"]), **options)
    except IncompleteSearch as incomplete:
        return incomplete.run


def render_search_form() -> dict | None:
    """Return the search settings when the visitor submits the form."""
    with st.form("search_form", border=False):
        term_column, place_column, age_column = st.columns([3, 2, 1])
        term = term_column.text_input("Posisi atau kata kunci", placeholder="Contoh: data analyst, admin, GIS")
        location = place_column.text_input("Lokasi", value="Indonesia", help="Kota atau negara. Contoh: Surabaya.")
        age = age_column.selectbox("Diposting dalam", list(AGE_OPTIONS), index=2)

        sites = []
        st.markdown("Cari di")
        for column, site in zip(st.columns(len(INDONESIA_SITES)), INDONESIA_SITES):
            if column.checkbox(SOURCE_LABELS[site], value=site in DEFAULT_SITES, help=SOURCE_HELP[site]):
                sites.append(site)

        with st.expander("Pengaturan lain"):
            results_wanted = st.slider("Jumlah lowongan per situs", 10, 50, 20, 10)
            include_unknown_dates = st.checkbox("Tampilkan juga lowongan tanpa tanggal posting")
            countries = sorted(country.value for country in Country)
            country = st.selectbox(
                "Negara untuk Indeed, JobStreet/SEEK dan Glassdoor", countries,
                index=countries.index("indonesia"), format_func=str.title,
            )
            abroad = st.multiselect(
                "Situs untuk kerja di luar negeri",
                [site for site in SUPPORTED_SITES if site not in INDONESIA_SITES],
                format_func=SOURCE_LABELS.get,
                help="Situs ini tidak memuat lowongan di Indonesia.",
            )
            proxy = st.text_input(
                "Proxy (opsional)", type="password", placeholder="http://user:pass@host:port",
                help="Dipakai untuk pencarian ini saja dan tidak disimpan.",
            )
            custom_exclude = st.text_input("Kata yang dikecualikan di Google Jobs", placeholder="Contoh: magang")
            exclude_age = st.checkbox("Kecualikan lowongan dengan batas usia di Google Jobs")

        submitted = st.form_submit_button("Cari lowongan", type="primary", width="stretch")

    if not submitted:
        return None
    if not term.strip():
        st.error("Isi posisi atau kata kunci dulu.")
        return None
    if "glassdoor" in abroad and not glassdoor_supports_country(country):
        st.warning(f"Glassdoor tidak mendukung {country.title()}, jadi dilewati.")
        abroad.remove("glassdoor")
    if not sites + abroad:
        st.error("Pilih minimal satu situs.")
        return None
    return {
        "term": term.strip(), "location": location.strip(), "hours_old": AGE_OPTIONS[age], "sites": sites + abroad,
        "country": country, "results_wanted": results_wanted, "include_unknown_dates": include_unknown_dates,
        "proxy": proxy, "custom_exclude": custom_exclude, "exclude_age": exclude_age,
    }


def run_search(settings: dict) -> None:
    waiting = st.empty()
    with waiting.container():
        with st.spinner("Mencari lowongan. Biasanya kurang dari setengah menit..."):
            render_verse()
            run = find_jobs(settings)
            dated = validate_jobs(run.jobs, settings["hours_old"], include_unknown_dates=settings["include_unknown_dates"])
            jobs = deduplicate_jobs(dated)
            if not jobs.empty:
                jobs["Work Type"] = jobs.apply(categorize_work_type, axis=1)
                jobs = process_job_data(score_jobs(jobs, settings["term"], settings["location"]))
                jobs["match"] = jobs["Relevance"].map(MATCH_LABELS)
                jobs["source"] = jobs["site"].map(SOURCE_LABELS).fillna(jobs["site"])
    waiting.empty()

    state.jobs = jobs
    state.search = {
        # The proxy can hold a password, so it is not kept after the search.
        **{key: value for key, value in settings.items() if key != "proxy"},
        "sources": run.source_health,
        "outside_dates": len(run.jobs) - len(dated),
        "duplicates": len(dated) - len(jobs),
    }
    state.shown = PAGE_SIZE


def plain(text) -> str:
    """Show listing text as written, not as Markdown."""
    return re.sub(r"([\\`*_{}\[\]()#+.!|$~:<>-])", r"\\\1", str(text))


def readable_date(value) -> str:
    day = pd.to_datetime(value, errors="coerce")
    return "tanggal tidak disebut" if pd.isna(day) else f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def render_search_notes(search: dict) -> None:
    counts = [f"{SOURCE_LABELS.get(item['source'], item['source'])} {item['result_count']}" for item in search["sources"]]
    notes = [f"Ditemukan: {', '.join(counts)}."]
    if search["outside_dates"]:
        notes.append(f"{search['outside_dates']} dibuang karena tanggalnya terlalu lama atau tidak ada.")
    if search["duplicates"]:
        notes.append(f"{search['duplicates']} lowongan ganda digabung.")
    st.caption(" ".join(notes))

    links = " · ".join(f"[{name}]({url})" for name, url in build_manual_search_links(
        search["term"], search["location"], search["hours_old"], search["custom_exclude"], search["exclude_age"]
    ))
    problems = [
        f"**{SOURCE_LABELS.get(item['source'], item['source'])}** "
        + SOURCE_PROBLEMS.get(item["status"], "gagal dibaca. Ini bukan berarti tidak ada lowongan")
        for item in search["sources"] if item["status"] not in {"SUCCESS", "EMPTY"}
    ]
    if problems:
        st.warning(". ".join(problems) + f".\n\nCari juga di: {links}")
    else:
        st.markdown(f"Cari juga di: {links}")
    # BambooHR asks search engines to leave its job pages out, so no Google link can find them.
    st.button(
        f"Cari “{plain(search['term'])}” di BambooHR", key="search-bamboohr", on_click=search_bamboohr,
        args=(search["term"], search["location"]), help="Lowongan dari halaman karier perusahaan dan NGO yang tidak muncul di Google.",
    )


def search_bamboohr(term: str, location: str) -> None:
    """Repeat the visitor's search in the tab for company career pages."""
    state.company_term, state.company_location = term, location
    state.company_requested = True
    state.tab = COMPANY_TAB


def change_status(job: dict, key: str) -> None:
    set_status(job, state[key])


def set_status(job: dict, status: str) -> None:
    is_new = job["job_url"] not in saved_jobs.statuses_by_url(state.saved)
    state.saved = saved_jobs.update_statuses(state.saved, pd.DataFrame([{**job, "status": status}]))
    if status == saved_jobs.NEW:
        st.toast("Dihapus dari Daftar saya.")
    elif is_new:
        st.toast("Disimpan ke Daftar saya. Unduh daftarnya sebelum menutup halaman.")
    else:
        st.toast(f"Status diubah: {status}.")


def render_job_card(job: dict, place: str) -> None:
    """One job, used for both the results and the saved list."""
    status_key = f"{place}-{job['job_url']}"
    status = saved_jobs.statuses_by_url(state.saved).get(job["job_url"])

    with st.container(border=True):
        facts, actions = st.columns([3, 1], vertical_alignment="center")
        with facts:
            st.markdown(f"#### {plain(job['title'])}")
            where = [job["company"], job["location"], job.get("Work Type") if job.get("Work Type") != "Di lokasi" else ""]
            st.markdown(" · ".join(plain(part) for part in where if part))
            salary = f"Gaji: {job['salary']}" if job["salary"] and job["salary"] != NO_SALARY else "Gaji tidak disebut"
            if job.get("umk_check"):
                salary += f" · {job['umk_check']}"
            st.badge(plain(salary), color=UMK_COLORS.get(job.get("umk_check"), "gray"))
            details = [f"Diposting {readable_date(job['date_posted'])}", job["source"]]
            if job.get("match"):
                details.append(f"Kecocokan {job['match'].lower()}")
            st.caption(" · ".join(details))
        with actions:
            st.link_button("Buka lowongan", job["job_url"], width="stretch")
            if status:
                # Set before the widget is drawn, so both tabs always show the same status.
                state[status_key] = status
                st.selectbox(
                    "Status lamaran", saved_jobs.STATUSES[1:] + (saved_jobs.NEW,), key=status_key,
                    format_func=lambda option: "Hapus dari daftar" if option == saved_jobs.NEW else option,
                    on_change=change_status, args=(job, status_key),
                )
            else:
                st.button("Simpan", key=f"save-{status_key}", width="stretch", on_click=set_status, args=(job, "Disimpan"))
        if place != "saved":
            with st.expander("Detail"):
                render_job_detail(job, status_key)


def render_job_detail(job: dict, key: str) -> None:
    if job.get("match"):
        st.markdown(f"**Kecocokan {job['match'].lower()}:** {job['Why Match']}.")
    if job["umk"]:
        st.markdown(
            f"**Upah minimum {umk_year()}** di {job['umk'].replace(': ', ' adalah ')}. "
            "[Hitung biaya hidup di Nafkah ↗](https://nafkah.adenaufal.com/)"
        )
    links = " · ".join(f"[{name}]({url})" for name, url in build_google_research_links(job))
    st.markdown(f"**Periksa perusahaannya di Google:** {links}")
    st.download_button(
        "Unduh catatan lowongan", build_research_brief(job).encode("utf-8"), "catatan-lowongan.md", "text/markdown",
        key=f"brief-{key}", on_click="ignore",
    )
    description = job.get("description")
    if isinstance(description, str) and description.strip():
        st.markdown("**Deskripsi**")
        # Headings from the listing would be larger than the job title.
        st.markdown(re.sub(r"^#{1,6}\s*(.+?)\s*#*$", r"**\1**", description, flags=re.MULTILINE))
    else:
        st.caption("Deskripsi hanya ada di halaman aslinya.")


def choose_jobs(jobs: pd.DataFrame) -> pd.DataFrame:
    """Apply the visitor's filters. A filter that changes nothing is not shown."""
    weak = jobs["match"] == "Rendah"
    # When every result is weak, hiding them would leave an empty page.
    can_hide = bool(weak.any() and not weak.all())
    with st.expander("Urutkan dan saring" + (f" · {weak.sum()} kurang cocok" if can_hide else "")):
        order = st.selectbox("Urutkan", list(SORT_OPTIONS))
        available = [work_type for work_type in WORK_TYPES if (jobs["Work Type"] == work_type).any()]
        work_type = "Semua"
        if len(available) > 1:
            work_type = st.selectbox(
                "Cara kerja", ["Semua", *available], help="'Di lokasi' berarti tidak ada keterangan remote atau hybrid.",
            )
        show_weak = can_hide and st.checkbox(f"Tampilkan juga {weak.sum()} lowongan yang kurang cocok")
    if can_hide and not show_weak:
        jobs = jobs[~weak]
    if work_type != "Semua":
        jobs = jobs[jobs["Work Type"] == work_type]
    column = SORT_OPTIONS[order]
    return jobs.sort_values(column, ascending=False, na_position="last", kind="stable") if column else jobs


def render_results() -> None:
    search, jobs = state.search, state.jobs
    if search is None:
        st.info("Isi posisi yang kamu cari, lalu tekan **Cari lowongan**.")
        return
    if jobs.empty:
        st.header("Belum ada lowongan yang cocok", anchor=False)
        st.markdown("Coba kata kunci yang lebih umum, atau pilih rentang tanggal yang lebih panjang.")
        render_search_notes(search)
        return

    st.header(f"{len(jobs)} lowongan untuk “{plain(search['term'])}”", anchor=False)
    render_search_notes(search)
    visible = choose_jobs(jobs)
    if state.saved.empty:
        st.caption("Tekan **Simpan** pada lowongan untuk mencatatnya di **Daftar saya**.")
    else:
        st.caption(f"{len(state.saved)} lowongan ada di **Daftar saya**. Unduh daftarnya sebelum menutup halaman.")
    if visible.empty:
        st.info("Tidak ada lowongan dengan saringan ini.")
    for job in visible.head(state.shown).to_dict("records"):
        render_job_card(job, "results")

    hidden = len(visible) - state.shown
    if hidden > 0 and st.button(f"Tampilkan {min(PAGE_SIZE, hidden)} lagi ({hidden} belum tampil)", width="stretch"):
        state.shown += PAGE_SIZE
        st.rerun()

    export = visible.assign(status=visible["job_url"].map(saved_jobs.statuses_by_url(state.saved)).fillna(saved_jobs.NEW))
    st.download_button(
        f"Unduh {len(export)} lowongan ini (CSV)", saved_jobs.to_csv(export[EXPORT_COLUMNS]),
        f"lowongan_{datetime.now():%Y-%m-%d_%H%M}.csv", "text/csv", on_click="ignore",
    )


@st.cache_resource(ttl="12h", max_entries=1, show_spinner=False)
def company_jobs() -> bamboohr.JobList:
    """One copy for all visitors. Nothing may change it."""
    return bamboohr.download_jobs()


@st.cache_data(ttl="15m", max_entries=50, show_spinner=False)
def one_company(company: str, number: str) -> bamboohr.JobList:
    return bamboohr.read_company(company, number)


def find_company_jobs(term: str, location: str) -> dict | None:
    link = bamboohr.parse_link(term)
    try:
        with st.spinner("Membaca lowongan dari halaman karier perusahaan..."):
            listing = one_company(*link) if link else company_jobs()
    except LookupError:
        return {"jobs": pd.DataFrame(), "missing": True}
    except Exception:  # Both sources belong to someone else, so anything can be wrong with them.
        return None
    found = listing.jobs if link else bamboohr.find_jobs(listing.jobs, term, location)
    jobs = validate_jobs(found.head(MAX_COMPANY_JOBS))
    if not jobs.empty:
        jobs["Work Type"] = jobs.apply(categorize_work_type, axis=1)
        jobs = process_job_data(jobs).assign(source="BambooHR")
    return {"jobs": jobs, "total": len(found), "checked_on": listing.checked_on}


def render_company_jobs() -> None:
    st.header("Halaman karier perusahaan", anchor=False)
    st.markdown(
        "Lowongan langsung dari halaman karier perusahaan dan organisasi di seluruh dunia yang memakai BambooHR, "
        "misalnya Climate Policy Initiative dan Green School Bali. Sebagian mungkin tidak dipasang di situs lowongan lain."
    )
    with st.form("company_form", border=False):
        term_column, place_column = st.columns([3, 2])
        term = term_column.text_input(
            "Kata kunci atau link BambooHR", key="company_term", placeholder="Contoh: climate, atau https://c40.bamboohr.com/careers",
            help="Boleh dikosongkan. Link dibaca langsung dari halaman perusahaannya, dan lokasinya tidak dipakai.",
        )
        location = place_column.text_input(
            "Lokasi lowongan", key="company_location", help="Kota atau negara, dalam bahasa Inggris untuk luar negeri. Contoh: Singapore.",
        )
        submitted = st.form_submit_button("Tampilkan lowongan", type="primary", width="stretch")
    if state.pop("company_requested", False) or submitted:
        if not (term.strip() or location.strip()):
            st.error("Isi kata kunci atau lokasi dulu.")
            return
        state.company_search = find_company_jobs(term, location)
        state.company_query = (term, location)
        state.company_shown = PAGE_SIZE
        if state.company_search is None:
            st.warning("Daftar lowongannya sedang tidak bisa dibaca. Ini bukan berarti tidak ada lowongan. Coba lagi nanti.")

    query = state.get("company_query", ("",))[0].strip()
    if query and not bamboohr.parse_link(query):
        google = urlencode({"q": build_google_career_search_term(*state.company_query)})
        st.markdown(f"Cari juga perusahaan lain di [Google](https://www.google.com/search?{google}).")
    search = state.company_search
    if search is None:
        return
    jobs = search["jobs"]
    if search.get("missing"):
        st.info("Halaman itu tidak ada di BambooHR. Lowongannya mungkin sudah ditutup, atau alamatnya salah.")
        return
    if jobs.empty:
        st.info(
            "Perusahaan ini sedang tidak punya lowongan terbuka." if bamboohr.parse_link(query)
            else "Tidak ada lowongan yang cocok. Coba kosongkan kata kuncinya atau ganti lokasinya."
        )
        return
    st.subheader(f"{search['total']} lowongan", anchor=False)
    note = f"Data per {readable_date(search['checked_on'])}. Lowongan bisa sudah ditutup, jadi cek halaman aslinya."
    if search["total"] > len(jobs):
        note += f" Hanya {len(jobs)} yang terbaru ditampilkan. Tambahkan kata kunci supaya lebih sedikit."
    st.caption(note)
    for job in jobs.head(state.company_shown).to_dict("records"):
        render_job_card(job, "company")
    hidden = len(jobs) - state.company_shown
    if hidden > 0 and st.button(
        f"Tampilkan {min(PAGE_SIZE, hidden)} lagi ({hidden} belum tampil)", key="more-company", width="stretch",
    ):
        state.company_shown += PAGE_SIZE
        st.rerun()
    st.download_button(
        f"Unduh {len(jobs)} lowongan ini (CSV)", saved_jobs.to_csv(jobs.reindex(columns=COMPANY_EXPORT_COLUMNS)),
        f"lowongan-perusahaan_{datetime.now():%Y-%m-%d_%H%M}.csv", "text/csv", key="export-company", on_click="ignore",
    )


def render_saved_list() -> None:
    saved = state.saved
    st.header("Daftar saya", anchor=False)
    if saved.empty:
        st.info("Daftarmu masih kosong. Tekan **Simpan** pada sebuah lowongan di hasil pencarian.")
    else:
        st.warning("**Unduh daftar ini sebelum menutup halaman.** Daftarmu tidak disimpan di server.")
        st.download_button(
            "Unduh daftar saya (CSV)", saved_jobs.to_csv(saved),
            f"daftar-lamaran_{datetime.now():%Y-%m-%d}.csv", "text/csv", type="primary", on_click="ignore",
        )
        counts = saved["status"].value_counts()
        st.caption(" · ".join(f"{status}: {counts[status]}" for status in saved_jobs.STATUSES if status in counts))
        for job in saved.to_dict("records"):
            render_job_card(job, "saved")

    uploaded = st.file_uploader("Punya daftar dari kunjungan sebelumnya? Buka filenya di sini", type="csv")
    if uploaded and state.get("loaded_file") != uploaded.file_id:
        state.loaded_file = uploaded.file_id
        try:
            loaded = saved_jobs.from_csv(uploaded.getvalue())
        except ValueError as exc:
            st.error(f"{exc} Pilih file CSV yang kamu unduh dari tab ini.")
        else:
            # Jobs already in this session are newer than the file.
            state.saved = saved_jobs.update_statuses(loaded, saved)
            st.toast(f"{len(loaded)} lowongan dibuka dari file.")
            st.rerun()


st.title("🔎 Teman Cari Kerja")
st.markdown("Cari lowongan dari beberapa situs sekaligus, bandingkan gajinya dengan upah minimum, dan catat lamaranmu.")

search_tab, company_tab, saved_tab, guide_tab = st.tabs(
    ["Cari lowongan", COMPANY_TAB, "Daftar saya", "Panduan"], key="tab", on_change="rerun",
)
with search_tab:
    # After a search the form folds away, so the jobs are the first thing on a phone.
    # The state is set by hand because a visitor who reopened the form would otherwise keep it open.
    if state.pop("fold_form", False):
        state.form_open = False
    with st.expander(
        "Ubah pencarian" if state.search else "Cari lowongan",
        expanded=state.search is None, key="form_open", on_change="rerun",
    ):
        submitted_settings = render_search_form()
    if submitted_settings:
        run_search(submitted_settings)
        state.fold_form = True
        st.rerun()
    render_results()
with company_tab:
    render_company_jobs()
with saved_tab:
    render_saved_list()
with guide_tab:
    render_search_guide()
