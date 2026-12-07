from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Rekomendasi Restock - SAW Toko KJC",
    page_icon="ðŸ“¦",
    layout="wide",
)

# -----------------------------
# Konfigurasi metode SAW
# -----------------------------
CRITERIA = [
    {
        "code": "C1",
        "name": "Stok saat ini",
        "column": "stok",
        "type": "cost",
        "description": "Stok lebih rendah = lebih perlu restock",
    },
    {
        "code": "C2",
        "name": "Total terjual",
        "column": "total_terjual",
        "type": "benefit",
        "description": "Jumlah qty terjual pada transaksi approved",
    },
    {
        "code": "C3",
        "name": "Frekuensi transaksi",
        "column": "frekuensi_transaksi",
        "type": "benefit",
        "description": "Banyaknya nota transaksi yang memuat barang",
    },
    {
        "code": "C4",
        "name": "Total nilai penjualan",
        "column": "total_nilai_penjualan",
        "type": "benefit",
        "description": "Kontribusi nilai penjualan pada transaksi approved",
    },
]

CRITERIA_COLUMNS = [c["column"] for c in CRITERIA]
REQUIRED_COLUMNS = {"nama_barang", *CRITERIA_COLUMNS}
DEFAULT_WEIGHTS = {
    "C1": 0.35,
    "C2": 0.30,
    "C3": 0.20,
    "C4": 0.15,
}
BASE_DIR = Path(__file__).parent
DEFAULT_DATA_FILE = str(BASE_DIR / "data" / "data_restock_kjc.csv")

# -----------------------------
# Fungsi perhitungan SAW
# -----------------------------
def normalize_cost(values: pd.Series) -> pd.Series:
    """Normalisasi kriteria Cost (nilai lebih kecil lebih baik).

    Bentuk kanonis SAW untuk cost adalah rij = min(xj) / xij.
    Untuk menghindari pembagian dengan nol dan pembagian tak hingga ketika min(xj)=0,
    fungsi ini memakai fallback min-max untuk kasus min(xj)=0:
    rij = 1 - (xij - min(xj)) / (max(xj) - min(xj)).
    """
    values = pd.to_numeric(values, errors="coerce").fillna(0.0).clip(lower=0)
    values = values.replace([float("inf"), float("-inf")], 0.0)

    min_val = float(values.min())
    max_val = float(values.max())

    if max_val == min_val:
        return pd.Series(1.0, index=values.index)

    if min_val == 0:
        return 1.0 - (values - min_val) / (max_val - min_val)

    return min_val / values


def normalize_benefit(values: pd.Series) -> pd.Series:
    """Normalisasi kriteria Benefit (nilai lebih besar lebih baik): rij = xij / max(xj)."""
    values = pd.to_numeric(values, errors="coerce").fillna(0.0).clip(lower=0)
    values = values.replace([float("inf"), float("-inf")], 0.0)
    max_val = float(values.max())
    if max_val == 0:
        return pd.Series(0.0, index=values.index)
    return values / max_val


def compute_saw(df: pd.DataFrame, weights: dict[str, float]) -> dict[str, pd.DataFrame | pd.Series]:
    """Hitung SAW. weights berisi key C1..C4 yang nanti dinormalisasi totalnya menjadi 1."""
    original = df.copy().reset_index(drop=True)

    matrix = pd.DataFrame(index=original.index)
    for col in CRITERIA_COLUMNS:
        matrix[col] = pd.to_numeric(original[col], errors="coerce").fillna(0.0).clip(lower=0)
        matrix[col] = matrix[col].replace([float("inf"), float("-inf")], 0.0)

    normalized = pd.DataFrame(index=original.index)
    for criterion in CRITERIA:
        col = criterion["column"]
        if criterion["type"] == "benefit":
            normalized[col] = normalize_benefit(matrix[col])
        else:
            normalized[col] = normalize_cost(matrix[col])

    total_weight = sum(float(weights.get(c["code"], 0.0)) for c in CRITERIA)
    if total_weight == 0:
        raise ValueError("Minimal satu bobot kriteria harus lebih besar dari nol.")

    normalized_weights = {
        c["code"]: float(weights.get(c["code"], 0.0)) / total_weight for c in CRITERIA
    }

    weighted = pd.DataFrame(index=original.index)
    for criterion in CRITERIA:
        col = criterion["column"]
        contrib_col = f"kontribusi_{criterion['code']}"
        weighted[contrib_col] = normalized[col] * normalized_weights[criterion["code"]]

    score = weighted.sum(axis=1)
    score.name = "skor_saw"

    return {
        "matrix": matrix,
        "normalized": normalized,
        "weighted": weighted,
        "score": score,
        "weights": normalized_weights,
    }


def build_result(original: pd.DataFrame, score: pd.Series) -> pd.DataFrame:
    base_cols = ["nama_barang"]
    for optional_col in ["nama_kategori", "id"]:
        if optional_col in original.columns:
            base_cols.append(optional_col)

    result = original[base_cols + CRITERIA_COLUMNS].copy().reset_index(drop=True)
    result["skor_saw"] = pd.to_numeric(score, errors="coerce").fillna(0.0)

    max_score = result["skor_saw"].max()
    if max_score > 0:
        result["skor_0_100"] = result["skor_saw"] * 100.0
    else:
        result["skor_0_100"] = 0.0

    result["prioritas"] = result["skor_saw"].apply(priority_label)
    result = result.sort_values(["skor_saw", "nama_barang"], ascending=[False, True]).reset_index(drop=True)
    result["peringkat"] = result["skor_saw"].rank(ascending=False, method="min").astype(int)
    result = result.sort_values(["peringkat", "nama_barang"], ascending=[True, True]).reset_index(drop=True)
    return result


def priority_label(score: float) -> str:
    if score >= 0.75:
        return "Sangat Prioritas"
    if score >= 0.50:
        return "Prioritas"
    if score >= 0.25:
        return "Cukup"
    return "Rendah"


def clean_dataset(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(subset=["nama_barang"]).copy()
    df["nama_barang"] = df["nama_barang"].astype(str).str.strip()
    df = df[df["nama_barang"] != ""]

    for col in CRITERIA_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).clip(lower=0)
        df[col] = df[col].replace([float("inf"), float("-inf")], 0.0)

    return df.reset_index(drop=True)


# -----------------------------
# UI Streamlit
# -----------------------------
st.title("ðŸ“¦ Sistem Rekomendasi Barang yang Perlu Restock")
st.markdown(
    "**Metode:** Simple Additive Weighting (SAW)  \n"
    "**Studi Kasus:** Rekomendasi prioritas restock barang Toko KJC  \n"
    "Aplikasi mengurutkan barang berdasarkan kombinasi stok rendah dan tingkat permintaan barang."
)

with st.expander("Rumus SAW yang dipakai"):
    st.markdown(
        """
1. Matriks keputusan berisi alternatif barang dan kriteria **C1, C2, C3, C4**.
2. Normalisasi kriteria:
   - **Benefit** (nilai lebih besar lebih baik): `rij = xij / max(xj)`
   - **Cost** (nilai lebih kecil lebih baik): `rij = min(xj) / xij`
3. Skor preferensi: `Vi = Î£ (wj Ã— rij)`
4. Bobot yang dimasukkan dinormalisasi agar totalnya = 1.
5. Barang diurutkan berdasarkan skor `Vi` terbesar.

**Sifat kriteria:**
- C1 Stok saat ini â€” **Cost**
- C2 Total terjual â€” **Benefit**
- C3 Frekuensi transaksi â€” **Benefit**
- C4 Total nilai penjualan â€” **Benefit**

**Penanganan nilai nol:** jika `max(xj)=0`, normalisasi Benefit diisi 0. Untuk kriteria Cost, dipakai penanganan aman agar tidak terjadi pembagian dengan nol; khususnya jika `min(xj)=0`, dipakai fallback min-max. Nilai nol bukan satu-satunya dasar rekomendasi; barang dengan stok rendah + permintaan baik paling di atas.
        """
    )

# Sidebar
st.sidebar.header("Bobot Kriteria")
weights = {
    "C1": st.sidebar.slider(
        "C1 Stok saat ini (Cost)",
        min_value=0.0,
        max_value=1.0,
        value=DEFAULT_WEIGHTS["C1"],
        step=0.05,
    ),
    "C2": st.sidebar.slider(
        "C2 Total terjual (Benefit)",
        min_value=0.0,
        max_value=1.0,
        value=DEFAULT_WEIGHTS["C2"],
        step=0.05,
    ),
    "C3": st.sidebar.slider(
        "C3 Frekuensi transaksi (Benefit)",
        min_value=0.0,
        max_value=1.0,
        value=DEFAULT_WEIGHTS["C3"],
        step=0.05,
    ),
    "C4": st.sidebar.slider(
        "C4 Total nilai penjualan (Benefit)",
        min_value=0.0,
        max_value=1.0,
        value=DEFAULT_WEIGHTS["C4"],
        step=0.05,
    ),
}

top_n = st.sidebar.slider("Jumlah rekomendasi (Top-N)", min_value=1, max_value=50, value=10, step=1)

st.sidebar.header("Dataset")
uploaded_file = st.sidebar.file_uploader("Upload CSV (opsional)", type=["csv"])

@st.cache_data
def read_default_data(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def read_uploaded_data(file) -> pd.DataFrame:
    return pd.read_csv(file)


df_raw = None
data_source = None
if uploaded_file is not None:
    try:
        df_raw = read_uploaded_data(uploaded_file)
        data_source = "upload"
    except Exception as e:
        st.error(f"Gagal membaca file CSV hasil upload: {e}")
        st.stop()
else:
    try:
        df_raw = read_default_data(DEFAULT_DATA_FILE)
        data_source = "default"
    except FileNotFoundError:
        st.warning(
            "Dataset bawaan tidak ditemukan. Upload CSV atau letakkan file di `data/data_restock_kjc.csv`. "
            f"Kolom wajib: {sorted(REQUIRED_COLUMNS)}"
        )
        st.stop()

if data_source == "default":
    st.sidebar.success("Dataset bawaan: data/data_restock_kjc.csv")
else:
    st.sidebar.success("Dataset dari upload")

missing_cols = REQUIRED_COLUMNS - set(df_raw.columns)
if missing_cols:
    st.error(
        f"Kolom yang belum ada: {sorted(missing_cols)}. Kolom wajib: {sorted(REQUIRED_COLUMNS)}. "
        f"Kolom yang ditemukan: {list(df_raw.columns)}"
    )
    st.stop()

df = clean_dataset(df_raw)
if df.empty:
    st.error("Dataset kosong setelah pembersihan.")
    st.stop()

total_weight = sum(weights.values())
if total_weight == 0:
    st.error("Minimal satu bobot kriteria harus lebih besar dari nol.")
    st.stop()

# -----------------------------
# 1. Dataset
# -----------------------------
st.subheader("1. Dataset Barang + Data Penjualan")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Jumlah Barang", len(df))
c2.metric("Barang Stok Kosong", int((df["stok"] == 0).sum()))
c3.metric("Barang Pernah Terjual", int((df["total_terjual"] > 0).sum()))
c4.metric("Total Item Terjual", int(df["total_terjual"].sum()))

display_cols = ["nama_barang"] + (["nama_kategori"] if "nama_kategori" in df.columns else []) + CRITERIA_COLUMNS
st.dataframe(df[display_cols], width="stretch")
st.caption("Data penjualan dihitung dari transaksi penjualan `approved`; barang tanpa penjualan diberi nilai 0.")

# -----------------------------
# Perhitungan SAW
# -----------------------------
saw = compute_saw(df, weights)
matrix = saw["matrix"]
normalized = saw["normalized"]
weighted = saw["weighted"]
score = saw["score"]
normalized_weights = saw["weights"]
result = build_result(df, score)

# Tabel referensi kriteria
st.subheader("2. Kriteria & Bobot")
criteria_table = pd.DataFrame(CRITERIA)
criteria_table["kode"] = criteria_table["code"]
criteria_table["kriteria"] = criteria_table["name"]
criteria_table["sifat"] = criteria_table["type"]
criteria_table["kolom_data"] = criteria_table["column"]
criteria_table["bobot_input"] = criteria_table["code"].map(weights)
criteria_table["bobot_dinormalisasi"] = criteria_table["code"].map(normalized_weights)
criteria_table["keterangan"] = criteria_table["description"]
st.dataframe(
    criteria_table[["kode", "kriteria", "sifat", "kolom_data", "bobot_input", "bobot_dinormalisasi", "keterangan"]],
    width="stretch",
)

# Tabel perhitungan
st.subheader("3. Proses Perhitungan SAW")

named_matrix = matrix.copy()
named_matrix.insert(0, "nama_barang", df["nama_barang"])
named_matrix.insert(0, "no", range(1, len(df) + 1))

named_normalized = normalized.copy()
named_normalized.insert(0, "nama_barang", df["nama_barang"])
named_normalized.insert(0, "no", range(1, len(df) + 1))

named_weighted = weighted.copy()
named_weighted.insert(0, "nama_barang", df["nama_barang"])
named_weighted.insert(0, "no", range(1, len(df) + 1))
named_weighted["skor_saw"] = score

with st.expander("Matriks Keputusan (X)", expanded=False):
    st.dataframe(named_matrix, width="stretch")

with st.expander("Matriks Normalisasi (R)", expanded=False):
    st.dataframe(named_normalized, width="stretch")

with st.expander("Nilai Tertimbang (W Ã— R) + Skor", expanded=False):
    st.dataframe(named_weighted, width="stretch")

# -----------------------------
# Hasil rekomendasi
# -----------------------------
st.subheader("4. Hasil Rekomendasi Prioritas Restock")

recommended_cols = [
    "peringkat",
    "nama_barang",
] + (["nama_kategori"] if "nama_kategori" in result.columns else []) + [
    "stok",
    "total_terjual",
    "frekuensi_transaksi",
    "total_nilai_penjualan",
    "skor_saw",
    "skor_0_100",
    "prioritas",
]

top_result = result.head(top_n).copy()
st.dataframe(top_result[recommended_cols], width="stretch")

st.markdown("**Ringkasan rekomendasi:**")
for _, row in top_result.head(min(10, len(top_result))).iterrows():
    nama_kategori = f" ({row['nama_kategori']})" if "nama_kategori" in row else ""
    st.markdown(
        f"- **#{int(row['peringkat'])} {row['nama_barang']}**{nama_kategori} "
        f"â€” Skor SAW `{row['skor_saw']:.4f}` | stok `{int(row['stok'])}` | "
        f"total terjual `{int(row['total_terjual'])}` | {row['prioritas']}"
    )

if len(top_result) > 0:
    chart_data = top_result[["nama_barang", "skor_saw"]].set_index("nama_barang").sort_values("skor_saw")
    st.bar_chart(chart_data)

# Unduh hasil
csv_out = result.to_csv(index=False).encode("utf-8")
st.download_button(
    "Unduh hasil lengkap (CSV)",
    data=csv_out,
    file_name="rekomendasi_restock_saw_kjc.csv",
    mime="text/csv",
)

# -----------------------------
# Catatan
# -----------------------------
with st.expander("Catatan interpretasi"):
    st.markdown(
        """
- **Skor SAW** bukan jumlah stok, tetapi peringkat berbasis kriteria. Barang stok kosong bisa tetap tidak masuk Top-N jika tidak ada permintaan.
- Barang yang paling cocok direstock biasanya memiliki stok rendah **dan** total terjual/frekuensi transaksi/nilai penjualan tinggi.
- Bobot bisa disesuaikan sesuai kebijakan toko. Contoh: naikkan C1 kalau prioritas utama adalah mencegah stok kosong; naikkan C4 kalau ingin fokus barang kontribusi penjualan.
- Keputusan akhir tetap perlu dicek pemilik toko karena ada faktor di luar data (mis. lead time supplier, harga beli, musim, kuota budget restock).
        """
    )

