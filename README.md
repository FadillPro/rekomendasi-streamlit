# Sistem Pendukung Keputusan Rekomendasi Restock - Metode SAW

Aplikasi web **Streamlit** untuk merekomendasikan barang yang perlu di-restock di Toko KJC menggunakan metode **Simple Additive Weighting (SAW)**.

## Studi Kasus
Toko KJC mempunyai data barang + riwayat penjualan. Sistem mengurutkan barang mana yang paling prioritas direstock berdasarkan beberapa kriteria, bukan hanya melihat stok. 

## Kriteria

| Kode | Kriteria | Sifat | Keterangan |
|---|---|---|---|
| C1 | Stok saat ini | Cost | Nilai lebih rendah = lebih perlu restock |
| C2 | Total terjual | Benefit | Jumlah qty terjual pada transaksi `approved` |
| C3 | Frekuensi transaksi | Benefit | Banyaknya nota transaksi yang memuat barang |
| C4 | Total nilai penjualan | Benefit | Kontribusi nilai penjualan pada transaksi `approved` |

Bobot awal:
- C1 = 0.35
- C2 = 0.30
- C3 = 0.20
- C4 = 0.15

Bobot bisa diubah di sidebar aplikasi; sistem akan menormalisasi total bobot menjadi 1.

## Rumus SAW

1. **Matriks Keputusan**  
   Barang sebagai alternatif, kriteria C1–C4 sebagai kolom.

2. **Normalisasi**  
   - Benefit: `rij = xij / max(xj)`
   - Cost: `rij = min(xj) / xij`

   *Penanganan nilai nol untuk implementasi:* jika `max(xj)=0`, normalisasi Benefit diisi 0. Untuk kriteria Cost, dipakai penanganan aman agar tidak terjadi pembagian dengan nol; khususnya jika `min(xj)=0`, dipakai fallback min-max.

3. **Skor Preferensi**  
   `Vi = Σ (wj × rij)`

4. **Perangkingan**  
   Barang diurutkan berdasarkan `Vi` terbesar dan menampilkan Top-N rekomendasi.

## Dataset

File default:
```text
data/data_restock_kjc.csv
```

Kolom wajib:
- `nama_barang`
- `stok`
- `total_terjual`
- `frekuensi_transaksi`
- `total_nilai_penjualan`

Kolom tambahan opsional:
- `id`
- `nama_kategori`

Format contoh:
```csv
nama_barang,nama_kategori,stok,total_terjual,frekuensi_transaksi,total_nilai_penjualan
"RAM PC 8GB DDR4",Komponen,2,10,4,1500000
```

Kamu juga bisa upload CSV dari sidebar aplikasi.

## Sumber Data

Dataset ini dihasilkan dari proyek Laravel `inventariskjc`, database `database/database.sqlite`, dengan query yang menghitung:
- `barangs.stok`
- `SUM(barang_jual_details.jumlah)` AS `total_terjual`
- `COUNT(DISTINCT barang_jual_details.barang_jual_id)` AS `frekuensi_transaksi`
- `SUM(barang_jual_details.subtotal)` AS `total_nilai_penjualan`

Hanya transaksi penjualan berstatus `approval_status = 'approved'` yang dihitung. Barang tanpa penjualan diberi nilai 0.

## Cara Menjalankan di Lokal
```bash
python -m venv venv
# Windows PowerShell
venv\Scripts\Activate.ps1

pip install -r requirements.txt
streamlit run app.py
```

Buka `http://localhost:8501`.

## Output
- Matriks Keputusan
- Matriks Normalisasi
- Nilai Tertimbang + Skor
- Kriteria + Bobot
- Top-N rekomendasi barang restock
- Skor SAW per barang
- Download CSV hasil perangkingan

## Deploy ke Streamlit Community Cloud
1. Push project ini ke GitHub repository.
2. Buka [Streamlit Community Cloud](https://share.streamlit.io).
3. Buat aplikasi baru dari repository.
4. Pilih branch `main` dan file `app.py`.
5. Deploy untuk mendapatkan link publik.
