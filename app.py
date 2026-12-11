"""
HT Wedding - walkie-talkie (push-to-talk) untuk panitia acara pernikahan.

Suara lewat LiveKit Cloud (WebRTC). Tahan tombol = bicara, lepas = mendengar.
Tanpa database, tanpa akun: panitia masuk dengan link + kode akses acara.

Env var (semua di server/Vercel, jangan di git):
    LIVEKIT_URL         wss://NAMA-PROYEK.livekit.cloud
    LIVEKIT_API_KEY     diawali "API..."
    LIVEKIT_API_SECRET  rahasia penuh
    KODE_AKSES          kode masuk panitia (wajib, min. 6 karakter)
    EVENT_NAMA          judul di layar (opsional)
    EVENT_ID            awalan nama ruang, huruf kecil tanpa spasi (opsional)
    KANAL               daftar kanal dipisah koma (opsional)
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

TTL_DETIK = 12 * 3600
KANAL_BAWAAN = "Umum,MC,Katering,Dekorasi,Keamanan,Koordinator"
_TAHAN = {"Cache-Control": "no-store"}
_PERCOBAAN = {}  # ip -> [waktu, ...]; pembatas kasar (per instance serverless)
BATAS_PERCOBAAN, JENDELA_DETIK = 10, 60


def _env(nama, bawaan=""):
    return (os.environ.get(nama) or bawaan).strip()


def konfigurasi():
    """(url, kunci, rahasia) atau None kalau belum lengkap."""
    url, kunci, rahasia = _env("LIVEKIT_URL"), _env("LIVEKIT_API_KEY"), _env("LIVEKIT_API_SECRET")
    return (url, kunci, rahasia) if url and kunci and rahasia else None


def daftar_kanal():
    hasil = []
    for k in _env("KANAL", KANAL_BAWAAN).split(","):
        k = re.sub(r"\s+", " ", k).strip()[:24]
        if k and k not in hasil:
            hasil.append(k)
    return hasil or ["Umum"]


def _slug(teks):
    return re.sub(r"[^a-z0-9]+", "-", teks.lower()).strip("-") or "x"


def nama_ruang(kanal):
    return f"{_slug(_env('EVENT_ID', 'wedding'))}-{_slug(kanal)}"


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def buat_token(kunci, rahasia, identitas, nama, ruang, ttl=TTL_DETIK):
    """JWT akses LiveKit (HS256): masuk satu ruang, hanya boleh memancar dari mikrofon."""
    sekarang = int(time.time())
    muatan = {
        "iss": kunci, "sub": identitas, "jti": identitas, "name": nama,
        "nbf": sekarang - 10, "exp": sekarang + ttl,
        "video": {"roomJoin": True, "room": ruang, "canPublish": True, "canSubscribe": True,
                  "canPublishData": False, "canPublishSources": ["microphone"]},
    }
    isi = (_b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode()) + "."
           + _b64(json.dumps(muatan, separators=(",", ":"), ensure_ascii=False).encode()))
    tanda = hmac.new(rahasia.encode(), isi.encode(), hashlib.sha256).digest()
    return isi + "." + _b64(tanda)


def _terlalu_sering(ip):
    sekarang = time.time()
    catatan = [t for t in _PERCOBAAN.get(ip, []) if sekarang - t < JENDELA_DETIK]
    catatan.append(sekarang)
    _PERCOBAAN[ip] = catatan
    if len(_PERCOBAAN) > 2000:
        _PERCOBAAN.clear()
    return len(catatan) > BATAS_PERCOBAAN


def _ip():
    return (request.headers.get("x-forwarded-for") or request.remote_addr or "?").split(",")[0].strip()


@app.route("/")
def beranda():
    return render_template("ht.html", event=_env("EVENT_NAMA", "HT Wedding"), kanal=daftar_kanal(),
                           aktif=konfigurasi() is not None and len(_env("KODE_AKSES")) >= 6)


@app.route("/token", methods=["POST"])
def token():
    kode = _env("KODE_AKSES")
    cfg = konfigurasi()
    if cfg is None or len(kode) < 6:
        return jsonify({"galat": "layanan belum diaktifkan"}), 503, _TAHAN
    if _terlalu_sering(_ip()):
        return jsonify({"galat": "terlalu banyak percobaan, tunggu 1 menit"}), 429, _TAHAN
    d = request.get_json(silent=True) or {}
    nama = re.sub(r"\s+", " ", str(d.get("nama") or "")).strip()[:30]
    kanal = str(d.get("kanal") or "")
    if not hmac.compare_digest(str(d.get("kode") or "").encode(), kode.encode()):
        return jsonify({"galat": "kode salah"}), 403, _TAHAN
    if not nama:
        return jsonify({"galat": "nama wajib diisi"}), 400, _TAHAN
    if kanal not in daftar_kanal():
        return jsonify({"galat": "kanal tidak dikenal"}), 400, _TAHAN
    url, kunci, rahasia = cfg
    identitas = f"{_slug(nama)}-{secrets.token_hex(3)}"
    return jsonify({"token": buat_token(kunci, rahasia, identitas, nama, nama_ruang(kanal)),
                    "url": url, "kanal": kanal}), 200, _TAHAN


@app.route("/manifest.json")
def manifest():
    return jsonify({"name": _env("EVENT_NAMA", "HT Wedding"), "short_name": "HT Wedding", "start_url": "/",
                    "display": "standalone", "background_color": "#0A192F", "theme_color": "#0A192F",
                    "icons": [{"src": "/ikon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]})


@app.route("/ikon.svg")
def ikon():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="96" fill="#0A192F"/>'
           '<circle cx="256" cy="256" r="150" fill="none" stroke="#D4AF37" stroke-width="22"/>'
           '<path d="M256 170a40 40 0 0 1 40 40v50a40 40 0 0 1-80 0v-50a40 40 0 0 1 40-40zm-70 90a70 70 0 0 0 140 0M256 330v30" '
           'fill="none" stroke="#D4AF37" stroke-width="18" stroke-linecap="round"/></svg>')
    return svg, 200, {"Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=86400"}


if __name__ == "__main__":
    app.run(debug=True, port=5000)
