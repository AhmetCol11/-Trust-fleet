"""Güvenlik testleri: python -m unittest discover tests"""
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
_gecici = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_gecici.name) / "t.db")
os.environ["DATABASE_PATH"] = str(Path(_gecici.name) / "eski.db")
os.environ["API_ANAHTARI"] = "test-anahtari-0123456789"

import demo
from run import app, db
from app.models import Alarm, SesLog, Sofor, Yolcu


class Temel(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.c = app.test_client()

    def giris(self, kadi, sifre, tip="sofor", yol="/auth/login"):
        return self.c.post(yol, data={"login_type": tip, "kullanici_adi": kadi, "sifre": sifre})


class ErisimTesti(Temel):
    def test_yonetici_sayfalari_giris_ister(self):
        for yol in ("/admin", "/api/admin/konumlar"):
            self.assertEqual(self.c.get(yol).status_code, 302, yol)

    def test_sofor_yonetici_sayfasina_giremez(self):
        self.giris("ahmet", demo.DEMO_SIFRE)
        self.assertEqual(self.c.get("/index").status_code, 200)
        for yol in ("/admin", "/api/admin/konumlar"):
            self.assertEqual(self.c.get(yol).status_code, 403, yol)

    def test_sofor_yonetici_sekmesinden_giremez(self):
        self.giris("ahmet", demo.DEMO_SIFRE, "admin")
        self.assertEqual(self.c.get("/admin").status_code, 302)

    def test_yonetici_girer_ve_eski_sifre_gecmez(self):
        self.giris("admin", "admin" + "123", "admin")
        self.assertEqual(self.c.get("/admin").status_code, 302)
        self.giris("admin", demo.ADMIN_SIFRE, "admin")
        self.assertEqual(self.c.get("/admin").status_code, 200)
        self.assertEqual(self.c.get("/api/admin/konumlar").status_code, 200)

    def test_dis_siteye_yonlendirmez(self):
        for hedef in ("https://kotu.example", "//kotu.example", "/%5Ckotu.example", "///kotu.example"):
            r = app.test_client().post("/auth/login?next=" + hedef, data={
                "login_type": "sofor", "kullanici_adi": "ahmet", "sifre": demo.DEMO_SIFRE})
            self.assertTrue(r.location.endswith("/index"), (hedef, r.location))

    def test_csrf_anahtarsiz_istek_reddedilir(self):
        app.config["WTF_CSRF_ENABLED"] = True
        self.assertEqual(self.giris("ahmet", demo.DEMO_SIFRE).status_code, 400)
        sayfa = self.c.get("/auth/login").text
        formlar = re.findall(r"<form.*?</form>", sayfa, re.S)
        self.assertEqual(len(formlar), 3)
        for f in formlar:
            self.assertIn('name="csrf_token"', f)


class SifreTesti(Temel):
    def test_sifre_tuzlu_saklanir_ve_disari_verilmez(self):
        with app.app_context():
            a, m = (db.session.scalar(db.select(Sofor).filter_by(kullanici_adi=k)) for k in ("ahmet", "mehmet"))
            self.assertTrue(a.sifre_hash.startswith("scrypt:"))
            self.assertNotEqual(a.sifre_hash, m.sifre_hash)
            self.assertFalse([k for k in a.to_dict() if "sifre" in k])

    def test_kayit_giris_ve_sifirlama(self):
        self.c.post("/auth/yolcu_kayit", data={"ad_soyad": "Test Yolcu", "email": "y@test.local", "sifre": "ilk"})
        def iste(email):  # her istekte yeni oturum; oturuma özel CSRF anahtarı ayıklanır
            sayfa = app.test_client().post("/auth/yolcu_sifre_sifirla", data={"email": email}).text
            return re.sub(r"'X-CSRFToken', \"[^\"]+\"", "", sayfa)
        var, yok = iste("y@test.local"), iste("yok@test.local")
        self.assertEqual(var, yok)  # e-postanın kayıtlı olduğu anlaşılmaz
        with app.app_context():
            token = db.session.scalar(db.select(Yolcu).filter_by(email="y@test.local")).reset_token
        self.assertNotIn(token, var)
        yol = f"/auth/yolcu_sifre_yenile/{token}"
        self.c.post(yol, data={"sifre": "yeni"})
        self.assertEqual(self.c.get(yol).status_code, 302)  # tek kullanımlık
        self.c.post("/auth/login", data={"login_type": "yolcu", "yolcu_email": "y@test.local", "yolcu_sifre": "yeni"})
        self.assertEqual(self.c.get("/yolcu_plaka_sorgula").status_code, 200)

    def test_suresi_gecen_link_calismaz(self):
        with app.app_context():
            s = db.session.scalar(db.select(Sofor).filter_by(kullanici_adi="mehmet"))
            s.email, s.reset_token = "m@test.local", "eski-token"
            s.reset_token_expiry = (datetime.now() - timedelta(minutes=1)).isoformat()
            db.session.commit()
        self.assertEqual(self.c.get("/auth/sofor_sifre_yenile/eski-token").status_code, 302)


class GirdiTesti(Temel):
    def test_sesli_yanit_html_olarak_calismaz(self):
        kotu = "<img src=x onerror=alert(1)>"
        self.giris("ahmet", demo.DEMO_SIFRE)
        self.c.post("/api/vardiya_baslat", json={"metin": kotu})
        self.c.post("/api/ses_kaydet", json={"metin": kotu})
        self.c.post("/api/vardiya_bitir", json={"metin": kotu})
        y = app.test_client()
        y.post("/auth/login", data={"login_type": "admin", "kullanici_adi": "admin", "sifre": demo.ADMIN_SIFRE})
        sayfa = y.get("/admin").text
        self.assertIn("&lt;img src=x", sayfa)
        self.assertNotIn(kotu, sayfa)

    def test_bozuk_konum_reddedilir(self):
        self.giris("ahmet", demo.DEMO_SIFRE)
        for e in ("<b>", None, 999, "nan"):
            self.assertEqual(self.c.post("/api/sofor/konum_guncelle", json={"enlem": e, "boylam": 1}).status_code, 400)
        self.assertEqual(self.c.post("/api/sofor/konum_guncelle", json={"enlem": 40.2, "boylam": 32.6}).status_code, 200)


class MobilApiTesti(unittest.TestCase):
    def test_anahtar_ister_ve_ozet_dondurmez(self):
        import api
        import database
        database.sofor_ekle("A", "B", "ab", "06 T 1", "s1")
        c, b = api.app.test_client(), {"X-API-Key": os.environ["API_ANAHTARI"]}
        self.assertEqual(c.get("/api/admin/soforler").status_code, 401)
        self.assertNotIn("sifre", c.get("/api/admin/soforler", headers=b).text)
        self.assertEqual(c.post("/api/sofor/login", json={"kullanici_adi": "ab", "sifre": "x"}, headers=b).status_code, 401)
        r = c.post("/api/sofor/login", json={"kullanici_adi": "ab", "sifre": "s1"}, headers=b)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("sifre", r.text)


if __name__ == "__main__":
    unittest.main()
