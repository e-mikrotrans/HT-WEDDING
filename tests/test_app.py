import base64
import hashlib
import hmac
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update(LIVEKIT_URL="wss://contoh.livekit.cloud", LIVEKIT_API_KEY="APIkunci", LIVEKIT_API_SECRET="rahasia-uji",
                  KODE_AKSES="kode-uji-123", EVENT_NAMA="Acara Uji", EVENT_ID="uji-2026", KANAL="Umum, MC ,Katering")
import app as a  # noqa: E402

c = a.app.test_client()


def dekode(jwt):
    h, p, s = jwt.split(".")
    ok = hmac.compare_digest(s, a._b64(hmac.new(b"rahasia-uji", f"{h}.{p}".encode(), hashlib.sha256).digest()))
    return ok, json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


# halaman & aset
r = c.get("/")
assert r.status_code == 200 and b"Acara Uji" in r.data and b"Katering" in r.data
assert c.get("/manifest.json").json["short_name"] == "HT Wedding"
assert c.get("/ikon.svg").status_code == 200

# token benar
r = c.post("/token", json={"nama": "Budi", "kode": "kode-uji-123", "kanal": "MC"})
assert r.status_code == 200, r.data
ok, m = dekode(r.json["token"])
assert ok and m["video"]["room"] == "uji-2026-mc" and m["video"]["canPublishSources"] == ["microphone"]
assert m["name"] == "Budi" and m["exp"] - m["nbf"] > 11 * 3600 and r.json["url"].startswith("wss://")

# penolakan
assert c.post("/token", json={"nama": "X", "kode": "salah", "kanal": "MC"}).status_code == 403
assert c.post("/token", json={"nama": "", "kode": "kode-uji-123", "kanal": "MC"}).status_code == 400
assert c.post("/token", json={"nama": "X", "kode": "kode-uji-123", "kanal": "Rahasia"}).status_code == 400
assert c.post("/token", data="bukan json").status_code in (400, 403)

# pembatas percobaan
a._PERCOBAAN.clear()
kode = [c.post("/token", json={"nama": "X", "kode": "salah", "kanal": "MC"}).status_code for _ in range(12)]
assert kode[0] == 403 and kode[-1] == 429, kode

# env belum lengkap -> 503
a._PERCOBAAN.clear()
os.environ["KODE_AKSES"] = "abc"
assert c.post("/token", json={"nama": "X", "kode": "abc", "kanal": "MC"}).status_code == 503
print("SEMUA TES LOLOS")
