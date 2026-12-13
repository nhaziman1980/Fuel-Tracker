import streamlit as st
import pandas as pd
import datetime
import requests

# Konfigurasi Halaman Streamlit
st.set_page_config(
    page_title="Car Fuel Tracking App",
    page_icon="⛽",
    layout="wide"
)

# Pautan CSV Google Sheets & Web App URL Apps Script
SHEET_URLS = {
    "Myvi": "https://docs.google.com/spreadsheets/d/1KtqoUqeRxkgmjN-Y_YR918tRgYqsVUTDvEFszFSY-ig/export?format=csv&gid=1440292538",
    "Exora": "https://docs.google.com/spreadsheets/d/1KtqoUqeRxkgmjN-Y_YR918tRgYqsVUTDvEFszFSY-ig/export?format=csv&gid=1956630631"
}

# URL Web App Google Apps Script anda
APPS_SCRIPT_URL = "https://script.google.com/macros/s/AKfycbwiqSkGzLdJOuGSMdSnFH_q28AJBmBnU6pIvGMPqP-UM4AfydgqAv7F6hBsnS6_VEKV/exec"

st.title("🚗 Sistem Tracking & Analisis Pengisian Minyak")
st.markdown("Pantau penggunaan minyak, kos, dan kecekapan kenderaan anda (Myvi & Exora) dengan mudah.")

# Sidebar untuk pilih kereta
car_choice = st.sidebar.selectbox("Pilih Kenderaan", ["Myvi", "Exora"])

@st.cache_data(ttl=10)
def load_data(url):
    try:
        df = pd.read_csv(url, dtype=str)
        return df
    except Exception:
        return None

# Muat turun data
data_url = SHEET_URLS[car_choice]
df = load_data(data_url)

if df is not None and not df.empty:
    # Bersihkan nama lajur (buang ruang kosong tersembunyi)
    df.columns = [c.strip() for c in df.columns]

    expected_cols = ["Tarikh", "RM", "Harga_Seliter", "Liter", "Odometer"]
    for col in expected_cols:
        if col not in df.columns:
            df[col] = "0"

    df = df.dropna(subset=["Tarikh"])

    # Tukar semua variasi format tarikh dengan selamat (Pandas 2.0+)
    df["Tarikh_Parsed"] = pd.to_datetime(
        df["Tarikh"].astype(str).str.strip(),
        format="mixed",
        dayfirst=True,
        errors="coerce"
    )

    # Buang SEMUA aksara selain digit dan titik perpuluhan (koma, non-breaking space, RM, km, dll.)
    for col in ["RM", "Harga_Seliter", "Liter", "Odometer"]:
        cleaned = df[col].astype(str).str.replace(r"[^\d.]", "", regex=True)
        df[col] = pd.to_numeric(cleaned, errors="coerce").fillna(0)

    # Susun ikut tarikh supaya pengiraan odometer sentiasa tepat
    df = df.sort_values("Tarikh_Parsed").reset_index(drop=True)

    df["Tahun"] = df["Tarikh_Parsed"].dt.year
    df["Bulan"] = df["Tarikh_Parsed"].dt.to_period("M").astype(str)

    menu = st.sidebar.radio("Navigasi", ["📊 Dashboard & Analisis", "📝 Key-In Data Baru", "📋 Senarai Data Asal"])

    if menu == "📊 Dashboard & Analisis":
        st.header(f"Analisis Penggunaan Minyak: {car_choice}")

        total_rm = df["RM"].sum()
        total_liter = df["Liter"].sum()
        avg_price = df[df["Harga_Seliter"] > 0]["Harga_Seliter"].mean() if len(df) > 0 else 0

        valid_odo = df[df["Odometer"] > 0]["Odometer"]
        latest_odo = valid_odo.max() if len(valid_odo) > 0 else 0
        tracked_km = (valid_odo.max() - valid_odo.min()) if len(valid_odo) > 1 else 0
        km_per_liter = (tracked_km / total_liter) if total_liter > 0 else 0

        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Jumlah Kos (RM)", f"RM {total_rm:,.2f}")
        col2.metric("Jumlah Liter", f"{total_liter:,.2f} L")
        col3.metric("Jumlah Jarak (Odo)", f"{latest_odo:,.0f} km")
        col4.metric("Kecekapan (km/L)", f"{km_per_liter:.2f} km/L")
        col5.metric("Purata Harga/L", f"RM {avg_price:.2f}")

        st.divider()

        # --- ANALISIS KECEKAPAN SETIAP 6 BULAN ---
        st.subheader("📉 Trend Kecekapan Minyak Setiap 6 Bulan (km/L)")
        st.caption("H1 = Januari–Jun | H2 = Julai–Disember")

        df_valid_date = df.dropna(subset=["Tarikh_Parsed"]).copy()
        if not df_valid_date.empty:
            df_valid_date["Tempoh_6Bln"] = df_valid_date["Tarikh_Parsed"].apply(
                lambda d: f"{int(d.year)}-H1" if d.month <= 6 else f"{int(d.year)}-H2"
            )

            records_6m = []
            prev_max_odo = None

            for period, group in df_valid_date.groupby("Tempoh_6Bln", sort=True):
                liter_6m = group["Liter"].sum()
                odo_group = group[group["Odometer"] > 0]["Odometer"]

                if not odo_group.empty:
                    curr_max_odo = odo_group.max()
                    curr_min_odo = odo_group.min()

                    if prev_max_odo is not None and curr_max_odo > prev_max_odo:
                        jarak_6m = curr_max_odo - prev_max_odo
                    else:
                        jarak_6m = curr_max_odo - curr_min_odo

                    prev_max_odo = curr_max_odo
                else:
                    jarak_6m = 0

                kecekapan_6m = round(jarak_6m / liter_6m, 2) if (liter_6m > 0 and jarak_6m > 0) else None

                records_6m.append({
                    "Tempoh (6 Bulan)": period,
                    "Jarak Dipandu (km)": int(round(jarak_6m, 0)),
                    "Jumlah Liter (L)": round(liter_6m, 2),
                    "Kecekapan (km/L)": kecekapan_6m
                })

            df_6m = pd.DataFrame(records_6m)

            chart_6m = df_6m.dropna(subset=["Kecekapan (km/L)"]).set_index("Tempoh (6 Bulan)")["Kecekapan (km/L)"]
            if not chart_6m.empty:
                st.line_chart(chart_6m)
            else:
                st.warning("Data tarikh dijumpai, tetapi tiada beza bacaan odometer yang sah untuk mengira km/L.")

            with st.expander("Lihat Jadual Terperinci Kecekapan 6 Bulan", expanded=True):
                st.dataframe(df_6m, use_container_width=True)
        else:
            st.warning("Tiada tarikh yang sah dapat dibaca daripada lajur 'Tarikh'. Semak tab 'Senarai Data Asal'.")

        st.divider()

        st.subheader("📅 Pecahan Mengikut Tahun")
        if not df["Tahun"].isna().all():
            yearly_summary = df.groupby("Tahun").agg(
                Jumlah_RM=("RM", "sum"),
                Jumlah_Liter=("Liter", "sum"),
                Jumlah_Isian=("RM", "count")
            ).reset_index()

            st.dataframe(yearly_summary, use_container_width=True)
            st.bar_chart(yearly_summary.set_index("Tahun")["Jumlah_RM"])
        else:
            st.info("Sila lengkapkan tarikh untuk melihat analisis tahunan.")

        st.subheader("📈 Trend Kos Bulanan (RM)")
        if not df["Bulan"].isna().all():
            monthly_summary = df.groupby("Bulan")["RM"].sum().reset_index()
            st.line_chart(monthly_summary.set_index("Bulan"))

    elif menu == "📝 Key-In Data Baru":
        st.header(f"Tambah Rekod Pengisian Baru ({car_choice})")
        st.markdown("Masukkan butiran pengisian minyak. Tekan butang **Hantar ke Google Sheets** di bawah dan data akan terus masuk secara automatik!")

        input_mode = st.radio(
            "Pilih Cara Pengisian:",
            ["Masukkan Jumlah (RM) -> Kira Liter Auto", "Masukkan Jumlah (Liter) -> Kira RM Auto"],
            horizontal=True
        )

        input_tarikh = st.date_input("Tarikh Pengisian", datetime.date.today())
        input_harga_seliter = st.number_input("Harga Seliter (RM/L)", value=1.99, min_value=0.0, format="%.2f")

        if "RM" in input_mode:
            input_rm = st.number_input("Jumlah Harga (RM)", min_value=0.0, format="%.2f")
            input_liter = (input_rm / input_harga_seliter) if input_harga_seliter > 0 else 0.0
            st.info(f"💡 Dianggar Liter: **{input_liter:.2f} L**")
        else:
            input_liter = st.number_input("Jumlah Liter (L)", min_value=0.0, format="%.2f")
            input_rm = input_liter * input_harga_seliter
            st.info(f"💡 Dianggar Harga: **RM {input_rm:.2f}**")

        input_odometer = st.number_input("Bacaan Odometer (km)", min_value=0.0, format="%.0f")

        if st.button("🚀 Hantar ke Google Sheets", type="primary"):
            formatted_date = input_tarikh.strftime("%d/%m/%Y")
            payload = {
                "tab": car_choice,
                "Tarikh": formatted_date,
                "RM": round(input_rm, 2),
                "Harga_Seliter": input_harga_seliter,
                "Liter": round(input_liter, 2),
                "Odometer": int(input_odometer)
            }

            try:
                response = requests.post(APPS_SCRIPT_URL, json=payload)
                if response.status_code == 200:
                    st.success(f"🎉 Tahniah! Data untuk {car_choice} berjaya dihantar dan direkodkan terus ke Google Sheets!")
                    st.json(payload)
                    st.balloons()
                    st.cache_data.clear()
                else:
                    st.error(f"Gagal menghantar data. Status code: {response.status_code}")
            except Exception as e:
                st.error(f"Ralat sambungan: {e}")

    elif menu == "📋 Senarai Data Asal":
        st.header(f"Rekod Data Penuh: {car_choice}")
        st.dataframe(df, use_container_width=True)

else:
    st.error("Gagal memuatkan data daripada pautan Google Sheets. Sila pastikan pautan adalah betul dan disetkan kepada 'Anyone with the link can view'.")
