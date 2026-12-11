import base64
import hashlib
import hmac
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update(LIVEKIT_URL="wss://contoh.livekit.cloud", LIVEKIT_API_KEY="APIkunci", LIVEKIT_API_SECRET="rahasia-uji",
                  ADMIN_KODE="admin-uji-123", EVENT_NAMA="Acara Uji", EVENT_ID="uji-2026", KANAL="Umum, MC ,Katering")
import app as a  # noqa: E402

c = a.app.test_client()
ADM = {"kode": "admin-uji-123"}


def dekode(jwt):
    h, p, s = jwt.split(".")
    ok = hmac.compare_digest(s, a._b64(hmac.new(b"rahasia-uji", f"{h}.{p}".encode(), hashlib.sha256).digest()))
    return ok, json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


# halaman & aset
r = c.get("/")
assert r.status_code == 200 and b"Acara Uji" in r.data and b"Katering" in r.data
assert b'id="kode"' not in r.data and b"disabled" not in r.data.split(b'id="masuk"')[1].split(b">")[0]
assert c.get("/admin").status_code == 302 and c.get("/admin").headers["Location"].endswith("/")  # satu pintu
mf = c.get("/manifest.json").json
assert mf["short_name"] == "HT Wedding" and mf["display"] == "standalone" and mf["start_url"] == "/"
assert {"192x192", "512x512"} <= {i["sizes"] for i in mf["icons"] if i["type"] == "image/png"}
for i in mf["icons"]:
    assert c.get(i["src"]).status_code == 200, i["src"]
sw = c.get("/sw.js")
assert sw.status_code == 200 and b"fetch" in sw.data and "javascript" in sw.headers["Content-Type"]
assert b"Klik pasang" in c.get("/").data
assert c.get("/static/ikon-180.png").status_code == 200

# token peserta: tanpa kode, tapi BELUM boleh bicara/mendengar
r = c.post("/token", json={"nama": "Budi", "kanal": "MC"})
assert r.status_code == 200, r.data
ok, m = dekode(r.json["token"])
v = m["video"]
assert ok and v["room"] == "uji-2026-mc" and v["roomJoin"] is True
assert v["canPublish"] is False and v["canSubscribe"] is False and "roomAdmin" not in v
assert m["name"] == "Budi" and m["exp"] - m["nbf"] > 11 * 3600 and r.json["url"].startswith("wss://")

# token ketua: kode admin benar -> langsung boleh bicara/mendengar, tidak ada roomAdmin
a._GAGAL_ADMIN.clear()
r = c.post("/token", json={"nama": "Siapa pun", "kanal": "MC", "kode": "admin-uji-123"})
assert r.status_code == 200 and r.json["ketua"] is True and r.json["nama"] == "Mashuri (Ketua)", r.data
assert c.post("/token", json={"kanal": "MC", "kode": "admin-uji-123"}).json["nama"] == "Mashuri (Ketua)"  # tanpa isi nama
ok, m = dekode(r.json["token"])
assert ok and m["sub"].startswith("ketua-") and m["video"]["canPublish"] is True and m["video"]["canSubscribe"] is True
assert "roomAdmin" not in m["video"]
assert c.post("/token", json={"nama": "Mashuri", "kanal": "MC", "kode": "salah"}).status_code == 403
assert c.post("/token", json={"nama": "Budi", "kanal": "MC"}).json["ketua"] is False
a._GAGAL_ADMIN.clear()

# penolakan input
assert c.post("/token", json={"nama": "", "kanal": "MC"}).status_code == 400
assert c.post("/token", json={"nama": "X", "kanal": "Rahasia"}).status_code == 400
assert c.post("/token", data="bukan json").status_code == 400

# pembatas percobaan token
a._PERCOBAAN.clear()
kode = [c.post("/token", json={"nama": "X", "kanal": "Rahasia"}).status_code for _ in range(a.BATAS_PERCOBAAN + 2)]
assert kode[0] == 400 and kode[-1] == 429, kode
a._PERCOBAAN.clear()

# token admin untuk API server: roomAdmin, singkat
ok, m = dekode(a.buat_token_admin("APIkunci", "rahasia-uji", "uji-2026-mc"))
assert ok and m["video"] == {"roomAdmin": True, "room": "uji-2026-mc"} and m["exp"] - m["nbf"] <= 120

# admin: kode salah / tanpa kode
a._GAGAL_ADMIN.clear()
for jalur in ("daftar", "izin", "keluarkan"):
    assert c.post(f"/admin/api/{jalur}", json={"kode": "salah"}).status_code == 403
    assert c.post(f"/admin/api/{jalur}", json={}).status_code == 403
a._GAGAL_ADMIN.clear()
kode = [c.post("/admin/api/daftar", json={"kode": "salah"}).status_code for _ in range(10)]
assert kode[0] == 403 and kode[-1] == 429, kode
assert c.post("/admin/api/daftar", json=ADM).status_code == 429  # terkunci walau kode benar
a._GAGAL_ADMIN.clear()

# admin: daftar peserta (LiveKit dipalsukan)
panggilan = []


def palsu(metode, ruang, badan):
    panggilan.append((metode, ruang, badan))
    if metode == "ListParticipants":
        if ruang == "uji-2026-katering":
            raise a.GalatLiveKit(404, "room does not exist")
        if ruang == "uji-2026-mc":
            return {"participants": [
                {"identity": "ani-1", "name": "Ani", "permission": {"canPublish": True, "canSubscribe": True}},
                {"identity": "budi-2", "name": "Budi", "permission": {"canSubscribe": False}},
                {"identity": "admin-ht", "name": "admin-ht"},
                {"identity": "ketua-mashuri-9", "name": "Mashuri", "permission": {"canPublish": True}}]}
        return {"participants": [{"identity": "cici-3", "name": "Cici", "permission": {"can_publish": True}}]}
    return {}


asli = a.panggil_livekit
a.panggil_livekit = palsu
r = c.post("/admin/api/daftar", json=ADM)
assert r.status_code == 200, r.data
orang = r.json["orang"]
assert [(o["nama"], o["kanal"], o["izin"]) for o in orang] == [("Budi", "MC", False), ("Ani", "MC", True), ("Cici", "Umum", True)], orang

# admin: ACC, cabut, keluarkan
panggilan.clear()
assert c.post("/admin/api/izin", json={**ADM, "ruang": "uji-2026-mc", "identitas": "budi-2", "boleh": True}).status_code == 200
m, ruang, badan = panggilan[-1]
assert m == "UpdateParticipant" and ruang == "uji-2026-mc" and badan["identity"] == "budi-2"
assert badan["permission"] == {"can_subscribe": True, "can_publish": True, "can_publish_data": False, "can_publish_sources": ["MICROPHONE"]}
assert c.post("/admin/api/izin", json={**ADM, "ruang": "uji-2026-mc", "identitas": "budi-2", "boleh": False}).status_code == 200
assert panggilan[-1][2]["permission"] == {"can_subscribe": False, "can_publish": False, "can_publish_data": False}
assert c.post("/admin/api/keluarkan", json={**ADM, "ruang": "uji-2026-mc", "identitas": "budi-2"}).status_code == 200
assert panggilan[-1][0] == "RemoveParticipant"
n = len(panggilan)
assert c.post("/admin/api/izin", json={**ADM, "ruang": "ruang-lain", "identitas": "x", "boleh": True}).status_code == 400
assert c.post("/admin/api/keluarkan", json={**ADM, "ruang": "uji-2026-mc"}).status_code == 400
assert len(panggilan) == n  # ruang asing / data kurang tidak diteruskan ke LiveKit


# tiket ACC: sekali di-ACC, masuk berikutnya langsung aktif
a._PERCOBAAN.clear()
tk = c.post("/token", json={"nama": "Dewi", "kanal": "MC"}).json["token"]
dipanggil = []


def palsu_tiket(metode, ruang, badan):
    dipanggil.append(metode)
    return {"identity": badan["identity"], "permission": {"canPublish": IZIN[0]}}


IZIN = [False]
a.panggil_livekit = palsu_tiket
r = c.post("/tiket", json={"token": tk})
assert r.status_code == 403 and dipanggil == ["GetParticipant"], r.data  # belum di-ACC -> tidak ada tiket
IZIN[0] = True
r = c.post("/tiket", json={"token": tk})
assert r.status_code == 200 and r.json["tiket"], r.data
tiket = r.json["tiket"]
assert a.baca_tiket(tiket) == "Dewi"
assert c.post("/tiket", json={"token": tk[:-3] + "xxx"}).status_code == 403  # token dipalsukan
assert c.post("/tiket", json={"token": "ngawur"}).status_code == 403
assert c.post("/tiket", json={}).status_code == 403
ketua_tk = c.post("/token", json={"nama": "K", "kanal": "MC", "kode": "admin-uji-123"}).json["token"]
assert c.post("/tiket", json={"token": ketua_tk}).status_code == 403  # ketua tidak butuh tiket
r = c.post("/token", json={"nama": "Siapa Saja", "kanal": "MC", "tiket": tiket})
ok, m = dekode(r.json["token"])
assert r.status_code == 200 and r.json["tiket_sah"] is True and r.json["nama"] == "Dewi" and r.json["ketua"] is False
assert m["video"]["canPublish"] is True and m["video"]["canSubscribe"] is True and m["name"] == "Dewi"
r = c.post("/token", json={"nama": "Dewi", "kanal": "MC", "tiket": tiket[:-2] + "zz"})
assert r.json["tiket_sah"] is False and dekode(r.json["token"])[1]["video"]["canPublish"] is False  # tiket palsu -> tetap menunggu
assert c.post("/token", json={"nama": "Dewi", "kanal": "MC"}).json["tiket_sah"] is None
assert a.baca_tiket(a.buat_tiket("Lama", ttl=-5)) is None  # kedaluwarsa
os.environ["TIKET_VERSI"] = "2"
assert a.baca_tiket(tiket) is None  # ganti versi = semua tiket dicabut
del os.environ["TIKET_VERSI"]
assert a.baca_tiket(tiket) == "Dewi"
a.panggil_livekit = asli


# galat LiveKit -> 502 (bukan crash)
def rusak(metode, ruang, badan):
    raise a.GalatLiveKit(401, "invalid token")


a.panggil_livekit = rusak
assert c.post("/admin/api/daftar", json=ADM).status_code == 502
assert c.post("/admin/api/izin", json={**ADM, "ruang": "uji-2026-mc", "identitas": "x", "boleh": True}).status_code == 502
a.panggil_livekit = asli

# env belum lengkap -> 503 (peserta & admin)
a._PERCOBAAN.clear()
os.environ["ADMIN_KODE"] = "pendek"
assert c.post("/token", json={"nama": "X", "kanal": "MC"}).status_code == 503
assert c.post("/admin/api/daftar", json={"kode": "pendek"}).status_code == 503
os.environ["ADMIN_KODE"] = "admin-uji-123"
os.environ["LIVEKIT_API_SECRET"] = ""
assert c.post("/token", json={"nama": "X", "kanal": "MC"}).status_code == 503
print("SEMUA TES LOLOS")
