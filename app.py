"""Teman Cari Kerja: Streamlit screen. Search logic lives in the other modules."""

from datetime import datetime

import pandas as pd
import streamlit as st
from jobspy.model import Country

import saved_jobs
from guide import render_search_guide
from intelligence import score_jobs
from opportunity import build_google_research_links, build_research_brief
from pipeline import categorize_work_type, deduplicate_jobs, process_job_data, validate_jobs
from salary import UMK_YEAR
from scraper import DEFAULT_SITES, INDONESIA_SITES, SOURCE_HELP, SOURCE_LABELS, SUPPORTED_SITES
from search_engine import search_sources
from utils import build_manual_search_links, glassdoor_supports_country, inject_custom_css, render_dua_cards

AGE_OPTIONS = {"24 jam": 24, "3 hari": 72, "7 hari": 168, "14 hari": 336, "30 hari": 720, "Kapan saja": 0}
MATCH_LABELS = {"Strong": "Tinggi", "Partial": "Sedang", "Weak": "Rendah", "Unknown": "Rendah"}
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
# Streamlit's table editor keeps edits by row number, so its key must change with its rows.
state.setdefault("results_version", 0)
state.setdefault("saved_version", 0)


def replace_saved(saved: pd.DataFrame) -> None:
    if not saved.equals(state.saved):
        state.saved = saved
        state.saved_version += 1


def render_search_form() -> dict | None:
    """Return the search settings when the visitor submits the form."""
    with st.form("search_form"):
        term_column, place_column, age_column = st.columns([3, 2, 1])
        term = term_column.text_input("Posisi atau kata kunci", placeholder="Contoh: data analyst, admin, GIS")
        location = place_column.text_input("Lokasi", value="Indonesia", help="Kota atau negara. Contoh: Surabaya.")
        age = age_column.selectbox("Diposting dalam", list(AGE_OPTIONS), index=2)

        sites = []
        st.caption("Cari di:")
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
            render_dua_cards()
            run = search_sources(
                settings["sites"], search_term=settings["term"], location=settings["location"],
                country_indeed=settings["country"], results_wanted=settings["results_wanted"],
                hours_old=settings["hours_old"], proxy=settings["proxy"],
            )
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
    state.results_version += 1


def render_source_summary(search: dict) -> None:
    counts = [f"{SOURCE_LABELS.get(item['source'], item['source'])}: {item['result_count']}" for item in search["sources"]]
    notes = [f"Ditemukan — {', '.join(counts)}."]
    if search["outside_dates"]:
        notes.append(f"{search['outside_dates']} dibuang karena tanggalnya terlalu lama atau tidak ada.")
    if search["duplicates"]:
        notes.append(f"{search['duplicates']} lowongan ganda digabung.")
    st.caption(" ".join(notes))
    for item in search["sources"]:
        if item["status"] not in {"SUCCESS", "EMPTY"}:
            name = SOURCE_LABELS.get(item["source"], item["source"])
            problem = SOURCE_PROBLEMS.get(item["status"], "gagal dibaca. Ini bukan berarti tidak ada lowongan")
            st.warning(f"**{name}** {problem}.")


def render_manual_links(search: dict) -> None:
    links = build_manual_search_links(
        search["term"], search["location"], search["hours_old"], search["custom_exclude"], search["exclude_age"]
    )
    st.markdown("**Cari juga di:** " + " · ".join(f"[{name}]({url})" for name, url in links))


def status_editor(frame: pd.DataFrame, columns: list[str], key: str) -> pd.DataFrame:
    return st.data_editor(
        frame[columns],
        column_config={
            "status": st.column_config.SelectboxColumn("Status", options=list(saved_jobs.STATUSES), required=True),
            "title": st.column_config.TextColumn("Posisi", width="medium"),
            "company": st.column_config.TextColumn("Perusahaan"),
            "location": st.column_config.TextColumn("Lokasi"),
            "Work Type": st.column_config.TextColumn("Cara kerja", help="'Di lokasi' berarti tidak ada keterangan remote atau hybrid."),
            "salary": st.column_config.TextColumn("Gaji"),
            "umk_check": st.column_config.TextColumn("Dibanding UMK", help=f"Perkiraan gaji dibanding upah minimum {UMK_YEAR} di kota itu."),
            "date_posted": st.column_config.TextColumn("Diposting"),
            "match": st.column_config.TextColumn("Kecocokan", help="Seberapa banyak kata kunci muncul di judul lowongan."),
            "source": st.column_config.TextColumn("Sumber"),
            "job_url": st.column_config.LinkColumn("Lowongan", display_text="Buka ↗"),
        },
        disabled=[column for column in columns if column != "status"],
        width="stretch", hide_index=True, key=key,
    )


def render_job_detail(jobs: pd.DataFrame, search: dict) -> None:
    st.subheader("Lihat satu lowongan")
    index = st.selectbox(
        "Pilih lowongan", list(jobs.index), label_visibility="collapsed",
        format_func=lambda i: f"{jobs.at[i, 'title']} — {jobs.at[i, 'company']}",
    )
    job = jobs.loc[index]
    st.markdown(f"**Alasan kecocokan:** {job['Why Match']}")
    st.markdown(f"**Gaji:** {job['salary']}" + (f" ({job['umk_check'][0].lower()}{job['umk_check'][1:]})" if job["umk_check"] else ""))
    if job["umk"]:
        st.markdown(
            f"**Upah minimum {UMK_YEAR}** — {job['umk']}. "
            "[Hitung biaya hidup di Nafkah ↗](https://nafkah.adenaufal.com/)"
        )
    description = job.get("description")
    if isinstance(description, str) and description.strip():
        with st.expander("Deskripsi lowongan"):
            st.markdown(description)
    else:
        st.caption("Situs ini tidak memberikan deskripsi di hasil pencarian. Baca di halaman aslinya.")
    open_column, download_column = st.columns(2)
    open_column.link_button("Buka lowongan asli", job["job_url"], type="primary", width="stretch")
    download_column.download_button(
        "Unduh catatan riset", build_research_brief(job.to_dict()).encode("utf-8"),
        "catatan-riset.md", "text/markdown", width="stretch",
    )
    st.markdown("**Periksa perusahaannya:** " + " · ".join(
        f"[{name}]({url})" for name, url in build_google_research_links(job.to_dict())
    ))


def render_results() -> None:
    search, jobs = state.search, state.jobs
    if search is None:
        st.info("Isi posisi yang kamu cari, lalu tekan **Cari lowongan**.")
        return
    if jobs.empty:
        st.subheader("Belum ada lowongan yang cocok")
        render_source_summary(search)
        st.markdown("Coba kata kunci yang lebih umum, atau pilih rentang tanggal yang lebih panjang.")
        render_manual_links(search)
        return

    st.subheader(f"{len(jobs)} lowongan untuk “{search['term']}”")
    render_source_summary(search)
    render_manual_links(search)

    filter_column, weak_column = st.columns(2, vertical_alignment="bottom")
    work_types = filter_column.multiselect("Cara kerja", WORK_TYPES, default=WORK_TYPES)
    weak_count = int((jobs["match"] == "Rendah").sum())
    # When every result is weak, hiding them would leave an empty table.
    show_weak = weak_count == len(jobs) or weak_count == 0 or weak_column.checkbox(
        f"Tampilkan juga {weak_count} lowongan yang kurang cocok"
    )
    visible = jobs[jobs["Work Type"].isin(work_types)]
    if not show_weak:
        visible = visible[visible["match"] != "Rendah"]
    if visible.empty:
        st.info("Tidak ada lowongan dengan filter ini.")
        return

    view = f"{state.results_version}-{show_weak}-{'-'.join(work_types)}"
    if state.get("view") != view:
        state.view = view
        state.view_statuses = saved_jobs.statuses_by_url(state.saved)
    visible = visible.assign(status=visible["job_url"].map(state.view_statuses).fillna(saved_jobs.NEW))
    columns = ["status", "job_url", "title", "company", "location", "Work Type", "salary", "date_posted", "match", "source"]
    if (visible["umk_check"] != "").any():
        columns.insert(7, "umk_check")
    st.caption("Ubah **Status** untuk menyimpan lowongan ke tab **Daftar saya**.")
    edited = status_editor(visible, columns, key=f"results-{view}")
    replace_saved(saved_jobs.update_statuses(state.saved, visible.assign(status=edited["status"])))

    st.download_button(
        "Unduh hasil ini (CSV)",
        saved_jobs.to_csv(visible.assign(status=edited["status"])[[*columns, "umk", "description"]]),
        f"lowongan_{datetime.now():%Y-%m-%d_%H%M}.csv", "text/csv",
    )
    render_job_detail(visible, search)


def render_saved_list() -> None:
    saved = state.saved
    st.subheader("Daftar saya")
    st.warning(
        "Daftar ini hanya ada di tab browser ini. **Unduh sebelum menutup halaman**, "
        "lalu buka lagi filenya saat kamu kembali.", icon="💾",
    )
    if saved.empty:
        st.info("Daftarmu masih kosong. Ubah Status sebuah lowongan di hasil pencarian untuk menyimpannya.")
    else:
        counts = saved["status"].value_counts()
        st.caption(" · ".join(f"{status}: {counts[status]}" for status in saved_jobs.STATUSES if status in counts))
        edited = status_editor(
            saved, ["status", "job_url", "title", "company", "location", "salary", "date_posted", "source"],
            key=f"saved-{state.saved_version}",
        )
        st.caption("Pilih status **Baru** untuk menghapus lowongan dari daftar.")
        st.download_button(
            "Unduh daftar saya (CSV)", saved_jobs.to_csv(state.saved),
            f"daftar-lamaran_{datetime.now():%Y-%m-%d}.csv", "text/csv", type="primary",
        )
        if not edited["status"].equals(saved["status"]):
            replace_saved(saved_jobs.update_statuses(saved, saved.assign(status=edited["status"])))
            state.results_version += 1
            st.rerun()

    uploaded = st.file_uploader("Buka daftar yang pernah diunduh", type="csv", key="saved_file")
    if uploaded and state.get("loaded_file") != uploaded.file_id:
        state.loaded_file = uploaded.file_id
        try:
            loaded = saved_jobs.from_csv(uploaded.getvalue())
        except ValueError as exc:
            st.error(str(exc))
        else:
            # Jobs already in this session are newer than the file.
            replace_saved(saved_jobs.update_statuses(loaded, saved) if not saved.empty else loaded)
            state.results_version += 1
            st.toast(f"{len(loaded)} lowongan dibuka dari file.")
            st.rerun()


st.title("🔎 Teman Cari Kerja")
st.markdown("Cari lowongan dari beberapa situs sekaligus, bandingkan gajinya dengan upah minimum, dan catat lamaranmu.")

search_tab, saved_tab, guide_tab = st.tabs(["Cari lowongan", "Daftar saya", "Panduan"])
with search_tab:
    submitted_settings = render_search_form()
    if submitted_settings:
        run_search(submitted_settings)
    render_results()
with saved_tab:
    render_saved_list()
with guide_tab:
    render_search_guide()
