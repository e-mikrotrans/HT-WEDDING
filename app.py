"""
HT Wedding - walkie-talkie (push-to-talk) untuk panitia acara pernikahan.

Suara lewat LiveKit Cloud (WebRTC). Tahan tombol = bicara, lepas = mendengar.
Tanpa database dan tanpa kode untuk panitia: siapa pun yang punya link boleh MASUK,
tetapi baru bisa bicara dan mendengar setelah di-ACC Ketua (dari layar HT-nya sendiri).
Status ACC disimpan di LiveKit sendiri (izin peserta), jadi tidak perlu database.
ACC cukup sekali: setelah di-ACC, HP panitia menyimpan tiket bertanda tangan sehingga masuk berikutnya langsung aktif.

Env var (semua di server/Vercel, jangan di git):
    LIVEKIT_URL         wss://NAMA-PROYEK.livekit.cloud
    LIVEKIT_API_KEY     diawali "API..."
    LIVEKIT_API_SECRET  rahasia penuh
    ADMIN_KODE          kode Ketua/admin (wajib, min. 8 karakter). Mengganti nilainya mencabut SEMUA tiket ACC
    KETUA_NAMA          opsional; nama Ketua di layar (bawaan "Mashuri (Ketua)")
    TIKET_VERSI         opsional; ubah nilainya untuk mencabut semua tiket ACC tanpa mengganti ADMIN_KODE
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
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, jsonify, redirect, render_template, request

app = Flask(__name__)

TTL_DETIK = 12 * 3600
TTL_TIKET = 30 * 24 * 3600
KANAL_BAWAAN = "Umum"  # satu kanal = pilihan kanal disembunyikan; isi env KANAL untuk banyak kanal
_TAHAN = {"Cache-Control": "no-store"}
_PERCOBAAN = {}  # ip -> [waktu, ...]; pembatas kasar (per instance serverless)
_GAGAL_ADMIN = {}  # ip -> [waktu kode admin salah, ...]
BATAS_PERCOBAAN, JENDELA_DETIK = 120, 60  # banyak panitia bisa satu wifi
BATAS_GAGAL_ADMIN = 8
MIN_KODE_ADMIN = 8
TIMEOUT_LK = 8


def _env(nama, bawaan=""):
    return (os.environ.get(nama) or bawaan).strip()


def konfigurasi():
    """(url, kunci, rahasia) atau None kalau belum lengkap."""
    url, kunci, rahasia = _env("LIVEKIT_URL"), _env("LIVEKIT_API_KEY"), _env("LIVEKIT_API_SECRET")
    return (url, kunci, rahasia) if url and kunci and rahasia else None


def layanan_aktif():
    return konfigurasi() is not None and len(_env("ADMIN_KODE")) >= MIN_KODE_ADMIN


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


def peta_ruang():
    """nama ruang -> nama kanal (hanya ruang milik acara ini)."""
    return {nama_ruang(k): k for k in daftar_kanal()}


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _jwt(kunci, rahasia, identitas, nama, video, ttl):
    sekarang = int(time.time())
    muatan = {"iss": kunci, "sub": identitas, "jti": identitas, "name": nama,
              "nbf": sekarang - 10, "exp": sekarang + ttl, "video": video}
    isi = (_b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode()) + "."
           + _b64(json.dumps(muatan, separators=(",", ":"), ensure_ascii=False).encode()))
    tanda = hmac.new(rahasia.encode(), isi.encode(), hashlib.sha256).digest()
    return isi + "." + _b64(tanda)


def buat_token(kunci, rahasia, identitas, nama, ruang, ttl=TTL_DETIK, izin=False):
    """JWT peserta: masuk satu ruang. Bawaan BELUM boleh bicara/mendengar (menunggu ACC); ketua langsung izin."""
    return _jwt(kunci, rahasia, identitas, nama,
                {"roomJoin": True, "room": ruang, "canPublish": izin, "canSubscribe": izin,
                 "canPublishData": False, "canPublishSources": ["microphone"]}, ttl)


def buat_token_admin(kunci, rahasia, ruang, ttl=60):
    """JWT singkat untuk memanggil API server LiveKit (daftar peserta, ACC, keluarkan)."""
    return _jwt(kunci, rahasia, "admin-ht", "admin-ht", {"roomAdmin": True, "room": ruang}, ttl)


def _kunci_tiket():
    _, _, rahasia = konfigurasi()
    return hashlib.sha256(f"tiket|{rahasia}|{_env('ADMIN_KODE')}|{_env('TIKET_VERSI')}".encode()).digest()


def buat_tiket(nama, ttl=TTL_TIKET):
    """Tiket ACC bertanda tangan (HMAC): bukti bahwa nama ini sudah disetujui."""
    isi = _b64(json.dumps({"n": nama, "e": int(time.time()) + ttl}, separators=(",", ":"), ensure_ascii=False).encode())
    return isi + "." + _b64(hmac.new(_kunci_tiket(), isi.encode(), hashlib.sha256).digest())


def baca_tiket(tiket):
    """Nama pemilik tiket bila sah dan belum kedaluwarsa, selain itu None."""
    try:
        isi, tanda = str(tiket).split(".")
        if not hmac.compare_digest(tanda, _b64(hmac.new(_kunci_tiket(), isi.encode(), hashlib.sha256).digest())):
            return None
        d = json.loads(base64.urlsafe_b64decode(isi + "=" * (-len(isi) % 4)))
        return str(d["n"])[:30] if int(d["e"]) > time.time() and d.get("n") else None
    except (ValueError, KeyError, TypeError):
        return None


def baca_jwt(jwt, rahasia):
    """Muatan JWT HS256 buatan kita bila tanda tangan sah dan belum kedaluwarsa, selain itu None."""
    try:
        h, p, t = str(jwt).split(".")
        if not hmac.compare_digest(t, _b64(hmac.new(rahasia.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())):
            return None
        m = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
        return m if int(m.get("exp", 0)) > time.time() else None
    except (ValueError, TypeError):
        return None


class GalatLiveKit(Exception):
    def __init__(self, status, pesan):
        super().__init__(pesan)
        self.status = status


def _http_livekit(url_wss):
    return re.sub(r"^ws", "http", url_wss.rstrip("/"), count=1)


def panggil_livekit(metode, ruang, badan):
    """Panggil RoomService LiveKit (Twirp JSON). Mengembalikan dict; GalatLiveKit bila gagal."""
    url, kunci, rahasia = konfigurasi()
    req = urllib.request.Request(
        f"{_http_livekit(url)}/twirp/livekit.RoomService/{metode}",
        data=json.dumps(badan).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + buat_token_admin(kunci, rahasia, ruang)})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_LK) as res:
            return json.loads(res.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            pesan = (json.loads(e.read().decode()) or {}).get("msg") or e.reason
        except Exception:  # noqa: BLE001 - badan galat tidak penting
            pesan = e.reason
        raise GalatLiveKit(e.code, str(pesan)[:120]) from e
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise GalatLiveKit(0, "tidak bisa menghubungi server suara") from e


def _terlalu_sering(ip):
    sekarang = time.time()
    catatan = [t for t in _PERCOBAAN.get(ip, []) if sekarang - t < JENDELA_DETIK]
    catatan.append(sekarang)
    _PERCOBAAN[ip] = catatan
    if len(_PERCOBAAN) > 2000:
        _PERCOBAAN.clear()
    return len(catatan) > BATAS_PERCOBAAN


def _admin_terkunci(ip):
    sekarang = time.time()
    return len([t for t in _GAGAL_ADMIN.get(ip, []) if sekarang - t < JENDELA_DETIK * 5]) >= BATAS_GAGAL_ADMIN


def _catat_gagal_admin(ip):
    sekarang = time.time()
    _GAGAL_ADMIN[ip] = [t for t in _GAGAL_ADMIN.get(ip, []) if sekarang - t < JENDELA_DETIK * 5] + [sekarang]
    if len(_GAGAL_ADMIN) > 2000:
        _GAGAL_ADMIN.clear()


def _ip():
    return (request.headers.get("x-forwarded-for") or request.remote_addr or "?").split(",")[0].strip()


@app.route("/")
def beranda():
    return render_template("ht.html", event=_env("EVENT_NAMA", "HT Wedding"), kanal=daftar_kanal(),
                           aktif=layanan_aktif())


@app.route("/token", methods=["POST"])
def token():
    cfg = konfigurasi()
    if not layanan_aktif():
        return jsonify({"galat": "layanan belum diaktifkan"}), 503, _TAHAN
    if _terlalu_sering(_ip()):
        return jsonify({"galat": "terlalu banyak percobaan, tunggu 1 menit"}), 429, _TAHAN
    d = request.get_json(silent=True) or {}
    kanal = str(d.get("kanal") or "")
    kode = str(d.get("kode") or "")
    ketua, tiket_nama = False, None
    if kode:  # Ketua: kode benar = satu identitas tetap, langsung boleh bicara/mendengar + bisa ACC
        ip = _ip()
        if _admin_terkunci(ip):
            return jsonify({"galat": "terlalu banyak salah, tunggu beberapa menit"}), 429, _TAHAN
        if not hmac.compare_digest(kode.encode(), _env("ADMIN_KODE").encode()):
            _catat_gagal_admin(ip)
            return jsonify({"galat": "kode ketua salah"}), 403, _TAHAN
        ketua = True
        nama = _env("KETUA_NAMA", "Mashuri (Ketua)")[:30]
    else:
        nama = re.sub(r"\s+", " ", str(d.get("nama") or "")).strip()[:30]
        tiket_nama = baca_tiket(d["tiket"]) if d.get("tiket") else None
        if tiket_nama:
            nama = tiket_nama
    if not nama:
        return jsonify({"galat": "nama wajib diisi"}), 400, _TAHAN
    if kanal not in daftar_kanal():
        return jsonify({"galat": "kanal tidak dikenal"}), 400, _TAHAN
    url, kunci, rahasia = cfg
    identitas = f"{'ketua-' if ketua else ''}{_slug(nama)}-{secrets.token_hex(3)}"
    return jsonify({"token": buat_token(kunci, rahasia, identitas, nama, nama_ruang(kanal), izin=ketua or bool(tiket_nama)),
                    "url": url, "kanal": kanal, "ketua": ketua, "nama": nama,
                    "tiket_sah": bool(tiket_nama) if d.get("tiket") else None}), 200, _TAHAN


@app.route("/tiket", methods=["POST"])
def tiket():
    """Tukar token peserta yang SUDAH di-ACC dengan tiket, supaya masuk berikutnya tidak perlu ACC lagi."""
    cfg = konfigurasi()
    if not layanan_aktif():
        return jsonify({"galat": "layanan belum diaktifkan"}), 503, _TAHAN
    if _terlalu_sering(_ip()):
        return jsonify({"galat": "terlalu banyak percobaan, tunggu 1 menit"}), 429, _TAHAN
    d = request.get_json(silent=True) or {}
    m = baca_jwt(d.get("token"), cfg[2])
    video = (m or {}).get("video") or {}
    ruang, identitas = str(video.get("room") or ""), str((m or {}).get("sub") or "")
    if not m or ruang not in peta_ruang() or not identitas or identitas.startswith("ketua-"):
        return jsonify({"galat": "token tidak sah"}), 403, _TAHAN
    try:
        info = panggil_livekit("GetParticipant", ruang, {"room": ruang, "identity": identitas})
    except GalatLiveKit as e:
        return jsonify({"galat": "belum di-ACC" if e.status == 404 else f"LiveKit: {e}"}), (403 if e.status == 404 else 502), _TAHAN
    if not _izin_peserta(info):
        return jsonify({"galat": "belum di-ACC"}), 403, _TAHAN
    nama = re.sub(r"\s+", " ", str(m.get("name") or "")).strip()[:30]
    if not nama:
        return jsonify({"galat": "token tidak sah"}), 403, _TAHAN
    return jsonify({"tiket": buat_tiket(nama)}), 200, _TAHAN


# ---------------------------------------------------------------- admin (ACC)

@app.route("/admin")
def halaman_admin():
    return redirect("/", code=302)  # Ketua masuk dari halaman utama (satu pintu)


def _cek_admin():
    """None bila admin sah; kalau tidak, (respons, status)."""
    if not layanan_aktif():
        return jsonify({"galat": "layanan belum diaktifkan"}), 503, _TAHAN
    ip = _ip()
    if _admin_terkunci(ip):
        return jsonify({"galat": "terlalu banyak salah, tunggu beberapa menit"}), 429, _TAHAN
    d = request.get_json(silent=True) or {}
    if not hmac.compare_digest(str(d.get("kode") or "").encode(), _env("ADMIN_KODE").encode()):
        _catat_gagal_admin(ip)
        return jsonify({"galat": "kode admin salah"}), 403, _TAHAN
    return None


def _izin_peserta(p):
    izin = p.get("permission") or {}
    return bool(izin.get("canPublish", izin.get("can_publish", False)))


def _ruang_sah(ruang):
    return ruang if ruang in peta_ruang() else None


@app.route("/admin/api/daftar", methods=["POST"])
def admin_daftar():
    tolak = _cek_admin()
    if tolak:
        return tolak
    peta = peta_ruang()

    def satu(ruang):
        try:
            hasil = panggil_livekit("ListParticipants", ruang, {"room": ruang})
        except GalatLiveKit as e:
            if e.status == 404:
                return ruang, []
            raise
        return ruang, hasil.get("participants") or []

    try:
        with ThreadPoolExecutor(max_workers=len(peta)) as kolam:
            semua = list(kolam.map(satu, peta))
    except GalatLiveKit as e:
        return jsonify({"galat": f"LiveKit: {e}"}), 502, _TAHAN
    orang = []
    for ruang, daftar in semua:
        for p in daftar:
            if not p.get("identity") or p.get("identity") == "admin-ht" or str(p.get("identity")).startswith("ketua-"):
                continue
            orang.append({"identitas": str(p["identity"]), "nama": str(p.get("name") or p["identity"])[:30],
                          "kanal": peta[ruang], "ruang": ruang, "izin": _izin_peserta(p)})
    orang.sort(key=lambda o: (o["izin"], o["kanal"], o["nama"].lower()))
    return jsonify({"orang": orang}), 200, _TAHAN


@app.route("/admin/api/izin", methods=["POST"])
def admin_izin():
    tolak = _cek_admin()
    if tolak:
        return tolak
    d = request.get_json(silent=True) or {}
    ruang, identitas = _ruang_sah(str(d.get("ruang") or "")), str(d.get("identitas") or "")[:80]
    if not ruang or not identitas:
        return jsonify({"galat": "data tidak lengkap"}), 400, _TAHAN
    boleh = bool(d.get("boleh"))
    izin = {"can_subscribe": boleh, "can_publish": boleh, "can_publish_data": False}
    if boleh:
        izin["can_publish_sources"] = ["MICROPHONE"]
    try:
        panggil_livekit("UpdateParticipant", ruang, {"room": ruang, "identity": identitas, "permission": izin})
    except GalatLiveKit as e:
        return jsonify({"galat": f"LiveKit: {e}"}), (404 if e.status == 404 else 502), _TAHAN
    return jsonify({"ok": True}), 200, _TAHAN


@app.route("/admin/api/keluarkan", methods=["POST"])
def admin_keluarkan():
    tolak = _cek_admin()
    if tolak:
        return tolak
    d = request.get_json(silent=True) or {}
    ruang, identitas = _ruang_sah(str(d.get("ruang") or "")), str(d.get("identitas") or "")[:80]
    if not ruang or not identitas:
        return jsonify({"galat": "data tidak lengkap"}), 400, _TAHAN
    try:
        panggil_livekit("RemoveParticipant", ruang, {"room": ruang, "identity": identitas})
    except GalatLiveKit as e:
        return jsonify({"galat": f"LiveKit: {e}"}), (404 if e.status == 404 else 502), _TAHAN
    return jsonify({"ok": True}), 200, _TAHAN


@app.route("/manifest.json")
def manifest():
    return jsonify({"name": _env("EVENT_NAMA", "HT Wedding"), "short_name": "HT Wedding", "id": "/", "start_url": "/",
                    "scope": "/", "lang": "id", "display": "standalone", "orientation": "portrait",
                    "background_color": "#0A192F", "theme_color": "#0A192F",
                    "icons": [{"src": "/static/ikon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                              {"src": "/static/ikon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                              {"src": "/static/ikon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
                              {"src": "/ikon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]})


@app.route("/sw.js")
def service_worker():
    """Service worker minimal (tanpa cache) supaya browser menawarkan 'Pasang di HP'."""
    js = ("self.addEventListener('install',function(){self.skipWaiting();});\n"
          "self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim());});\n"
          "self.addEventListener('fetch',function(){});\n")
    return js, 200, {"Content-Type": "application/javascript; charset=utf-8", "Cache-Control": "no-cache",
                     "Service-Worker-Allowed": "/"}


@app.route("/ikon.svg")
def ikon():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="96" fill="#0A192F"/>'
           '<circle cx="256" cy="256" r="150" fill="none" stroke="#D4AF37" stroke-width="22"/>'
           '<path d="M256 170a40 40 0 0 1 40 40v50a40 40 0 0 1-80 0v-50a40 40 0 0 1 40-40zm-70 90a70 70 0 0 0 140 0M256 330v30" '
           'fill="none" stroke="#D4AF37" stroke-width="18" stroke-linecap="round"/></svg>')
    return svg, 200, {"Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=86400"}


if __name__ == "__main__":
    app.run(debug=True, port=5000)
