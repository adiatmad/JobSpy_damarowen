"""The guide tab: how to read the results and how to search better."""

import streamlit as st

from salary import umk_year


def render_search_guide() -> None:
    st.header("Panduan", anchor=False)

    with st.expander("Cara membaca hasil", expanded=True):
        st.markdown(
            f"""
            - **Kecocokan tinggi:** semua kata kuncimu ada di judul lowongan.
            - **Kecocokan sedang:** sebagian kata kuncimu ada di judul.
            - **Kecocokan rendah:** kata kuncimu hanya ada di deskripsi, atau tidak ada sama sekali. Lowongan ini disembunyikan dulu. Buka **Urutkan dan saring** untuk melihatnya.
            - **UMK:** upah minimum resmi {umk_year()} di kota itu. "Mulai di bawah UMK" berarti angka terendahnya di bawah upah minimum, jadi tanyakan gaji pastinya.
            - **Kotak kuning:** ada situs yang gagal dibaca atau membatasi pencarian. Lowongannya mungkin tetap ada. Cek lewat link **Cari juga di**.
            - **Daftar saya:** lowongan yang kamu simpan dengan tombol **Simpan**. Setelah itu kamu bisa mengubah statusnya, misalnya menjadi "Dilamar". Daftar ini hilang saat halaman ditutup, jadi unduh dulu.

            Data upah minimum dari [Nafkah](https://nafkah.adenaufal.com/), CC-BY-4.0.
            """
        )

    with st.expander("Cara mencari dengan lebih tepat"):
        st.markdown(
            """
            1. Tulis satu nama posisi, misalnya "data analyst". Jangan menulis daftar keahlian.
            2. Mulai dari **Indonesia** dan **7 hari** terakhir. Persempit ke satu kota kalau hasilnya terlalu banyak.
            3. Kalau hasilnya sedikit, pilih rentang tanggal yang lebih panjang atau kata yang lebih umum.
            4. Ulangi pencarian yang sama setiap beberapa hari.
            5. Baca dulu lowongan dengan kecocokan tinggi, tetapi tetap cek isinya. Kecocokan hanya melihat kata, bukan isi pekerjaannya.
            """
        )

    with st.expander("Cek lowongan sebelum melamar"):
        st.markdown(
            """
            Ada lowongan yang terus dipasang padahal perusahaannya belum tentu sedang merekrut. Ada juga yang palsu. Curigai lowongan yang:

            - meminta uang, untuk alasan apa pun;
            - muncul berulang kali tanpa perubahan;
            - tidak menjelaskan pekerjaan atau timnya;
            - tidak ada di situs resmi perusahaan.

            Buka **Detail** pada lowongan untuk mencari perusahaannya di Google. Di situ juga ada **Unduh catatan lowongan**, berisi data lowongan dan daftar hal yang perlu kamu cek.

            Kalau lowongannya cocok, pilih satu atau dua pengalamanmu yang paling dekat dengan kebutuhan mereka, lalu tulis itu di lamaranmu. Jangan mengarang angka.
            """
        )

    with st.expander("Cari di luar aplikasi ini"):
        st.markdown(
            """
            **Situs perusahaan.** Ada perusahaan yang hanya memasang lowongan di situsnya sendiri. Setelah mencari, tekan **Cari … di BambooHR** untuk membuka pencarian yang sama di tab **Karier perusahaan**. Lowongan ini tidak muncul di Google. Punya link BambooHR? Tempel di kotak kata kunci di tab itu. Untuk perusahaan lain, buka **Halaman karier perusahaan (Google)** di baris **Cari juga di**.

            **X dan Threads.** Salin salah satu pencarian ini, lalu ganti `posisi` dengan pekerjaan yang kamu cari:

            - `"we are hiring" posisi`
            - `"join my team" posisi`
            - `"kirim CV ke" posisi`
            - `"dibutuhkan segera" posisi (WFH OR remote)`

            Di X, tambahkan `-giveaway -bot` kalau banyak hasil yang tidak berguna.
            """
        )

    with st.expander("Situs dan komunitas lain"):
        st.markdown(
            """
            - [Wasian](https://wasian.my.id/remoteworks/): daftar situs kerja lepas dan kerja jarak jauh.
            - [Awesome Remote Job](https://github.com/lukasz-madon/awesome-remote-job): daftar situs kerja jarak jauh, dalam bahasa Inggris.
            - [JobResume](https://jobresume.rndhri.com/): membuat CV dan mencatat lamaran, gratis.
            - [Nafkah](https://nafkah.adenaufal.com/): membandingkan upah minimum dengan perkiraan biaya hidup di tiap kota.
            - [Kabur Aja Dulu](https://discord.com/invite/KaburAjaDulu): komunitas Discord.

            Situs-situs ini bukan bagian dari Teman Cari Kerja.
            """
        )

    st.subheader("Kalau lamaranmu belum berhasil", anchor=False)
    st.markdown(
        "Ditolak berarti satu lamaran itu tidak berhasil, bukan berarti kamu tidak cukup bagus. Kamu tidak bisa mengatur "
        "keputusan perusahaan, tetapi kamu bisa menambah kesempatan: kirim lamaran ke lebih banyak tempat yang masuk akal, "
        "tunjukkan hasil kerjamu supaya orang bisa menemukanmu, dan hubungi kenalan lama maupun baru di bidangmu. "
        "Ini tidak menjamin kamu diterima, karena kondisi pasar kerja juga ikut menentukan."
    )
