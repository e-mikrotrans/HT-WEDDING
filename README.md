# HT Wedding

Walkie-talkie (push-to-talk) berbasis web untuk panitia acara pernikahan. Suara lewat LiveKit Cloud.
Tanpa database dan tanpa kode untuk panitia: siapa pun yang punya link bisa masuk, tetapi baru bisa
bicara dan mendengar setelah di-ACC admin di halaman `/admin`. Status ACC disimpan di LiveKit (izin peserta).

## Alur
1. Panitia buka link utama, isi nama + kanal, ketuk **Masuk HT**, lalu menunggu.
2. Admin buka `/admin`, masuk dengan `ADMIN_KODE`, lalu ketuk **ACC** (atau **ACC semua**).
3. Layar panitia otomatis berubah jadi siap bicara. HP panitia menyimpan tiket, jadi masuk berikutnya **tidak perlu ACC lagi**.
4. Admin bisa **Cabut** izin atau **Keluarkan** kapan saja (hanya berlaku untuk sesi itu; tiket tetap sah).
   Untuk mencabut SEMUA tiket: ganti `ADMIN_KODE` atau isi/ubah `TIKET_VERSI`, lalu redeploy.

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
| ADMIN_KODE | ya | kode halaman `/admin`, minimal 8 karakter, hanya untuk admin |
| TIKET_VERSI | tidak | ubah nilainya untuk mencabut semua tiket ACC |
| EVENT_NAMA | tidak | judul di layar |
| EVENT_ID | tidak | awalan nama ruang, huruf kecil tanpa spasi |
| KANAL | tidak | dipisah koma; bawaan `Umum` (satu kanal, pilihan kanal disembunyikan) |

Ganti `ADMIN_KODE` setelah acara selesai. Satu acara = satu deployment (atau ganti `EVENT_ID`).
