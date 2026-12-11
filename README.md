# HT Wedding

Walkie-talkie (push-to-talk) berbasis web untuk panitia acara pernikahan. Suara lewat LiveKit Cloud.
Tanpa database dan tanpa akun: panitia masuk lewat link + kode akses.

## Jalankan lokal
```
pip install -r requirements.txt
export LIVEKIT_URL=wss://NAMA-PROYEK.livekit.cloud
export LIVEKIT_API_KEY=API...
export LIVEKIT_API_SECRET=...
export KODE_AKSES=kodeRahasia123
python app.py
```
Tes: `python tests/test_app.py`

## Environment variable
| Nama | Wajib | Isi |
|---|---|---|
| LIVEKIT_URL | ya | `wss://...livekit.cloud` |
| LIVEKIT_API_KEY | ya | diawali `API` |
| LIVEKIT_API_SECRET | ya | rahasia penuh, hanya di server |
| KODE_AKSES | ya | minimal 6 karakter, dibagikan ke panitia |
| EVENT_NAMA | tidak | judul di layar |
| EVENT_ID | tidak | awalan nama ruang, huruf kecil tanpa spasi |
| KANAL | tidak | dipisah koma, bawaan `Umum,MC,Katering,Dekorasi,Keamanan,Koordinator` |

Ganti `KODE_AKSES` setelah acara selesai. Satu acara = satu deployment (atau ganti `EVENT_ID` + `KODE_AKSES`).
