import os

from werkzeug.security import generate_password_hash

import demo
from app import create_app, db
from app.models import ADMIN_KULLANICI, Sofor, Alarm, SesLog, VardiyaSesKaydi, YolcuYorum, AracKonum


def seed_demo_users(flask_app):
    """
    Demo kullanıcıları oluşturur; kullanıcı zaten varsa dokunmaz.
    Şifreler DEMO_SIFRE / ADMIN_SIFRE ortam değişkenlerinden gelir, yoksa
    rastgele üretilip terminale yazılır.
    """
    with flask_app.app_context():
        db.create_all()
        hesaplar = [(*s, demo.DEMO_SIFRE) for s in demo.SOFORLER]
        hesaplar.append(("Admin", "Merkez", ADMIN_KULLANICI, "", demo.ADMIN_SIFRE))
        for ad, soyad, kadi, plaka, sifre in hesaplar:
            if db.session.scalar(db.select(Sofor).filter_by(kullanici_adi=kadi)):
                continue
            db.session.add(Sofor(
                ad=ad, soyad=soyad, kullanici_adi=kadi,
                email=f"{kadi}@trustfleet.local", arac_plaka=plaka,
                sifre_hash=generate_password_hash(sifre)))
            demo.duyur(kadi, sifre)
        db.session.commit()


# ── Uygulama başlatma ─────────────────────────────────────────────────────────

app = create_app()
seed_demo_users(app)


@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'Sofor': Sofor,
        'Alarm': Alarm,
        'SesLog': SesLog,
        'VardiyaSesKaydi': VardiyaSesKaydi,
        'YolcuYorum': YolcuYorum,
        'AracKonum': AracKonum,
    }


if __name__ == '__main__':
    print("TrustFleet — Sürüş Güvenlik Sunucusu başlatılıyor...")
    # Ağa açmak için HOST=0.0.0.0 tanımla
    app.run(host=os.environ.get('HOST', '127.0.0.1'), port=5000, debug=False)
