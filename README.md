# HT Wedding

Walkie-talkie (push-to-talk) berbasis web untuk panitia acara pernikahan. Suara lewat LiveKit Cloud.
Tanpa database dan tanpa kode untuk panitia: siapa pun yang punya link bisa masuk, tetapi baru bisa
bicara dan mendengar setelah di-ACC admin di halaman `/admin`. Status ACC disimpan di LiveKit (izin peserta).

## Alur
1. **Panitia, pertama kali:** buka link utama, isi nama, ketuk **Masuk HT**, lalu menunggu ACC Ketua.
2. **Ketua (Mashuri):** di link yang sama ketuk **Masuk sebagai Ketua**, isi `ADMIN_KODE`. Tidak perlu isi nama
   (otomatis `KETUA_NAMA`, bawaan "Mashuri (Ketua)"). Ketua langsung bisa bicara dan melihat daftar **Menunggu ACC**
   (ACC / Tolak / ACC semua) dan **Sudah masuk** (Cabut / Keluarkan) di bawah tombol bicara.
3. **Panitia, berikutnya:** HP menyimpan tiket, jadi saat halaman dibuka langsung tersambung tanpa ACC; tinggal tekan tombol untuk bicara.
4. Cabut/Keluarkan hanya berlaku untuk sesi itu (tiket tetap sah). Untuk mencabut SEMUA tiket: ganti `ADMIN_KODE` atau ubah `TIKET_VERSI`, lalu redeploy.

## Jalankan lokal
```
pip install -r requirements.txt
export LIVEKIT_URL=wss://NAMA-PROYEK.livekit.cloud
export LIVEKIT_API_KEY=API...
export LIVEKIT_API_SECRET=...
export ADMIN_KODE=kodeAdminRahasia
python app.py
```
Tes: `python tests/test_app.py`

## Environment variable
| Nama | Wajib | Isi |
|---|---|---|
| LIVEKIT_URL | ya | `wss://...livekit.cloud` |
| LIVEKIT_API_KEY | ya | diawali `API` |
| LIVEKIT_API_SECRET | ya | rahasia penuh, hanya di server |
| ADMIN_KODE | ya | kode Ketua, minimal 8 karakter, hanya untuk Ketua |
| KETUA_NAMA | tidak | nama Ketua di layar, bawaan `Mashuri (Ketua)` |
| TIKET_VERSI | tidak | ubah nilainya untuk mencabut semua tiket ACC |
| EVENT_NAMA | tidak | judul di layar |
| EVENT_ID | tidak | awalan nama ruang, huruf kecil tanpa spasi |
| KANAL | tidak | dipisah koma; bawaan `Umum` (satu kanal, pilihan kanal disembunyikan) |

Ganti `ADMIN_KODE` setelah acara selesai. Satu acara = satu deployment (atau ganti `EVENT_ID`).
