"""Demo hesaplarının şifreleri: ortam değişkeninden gelir, yoksa rastgele üretilir.

Koda veya depoya şifre yazılmaz. Üretilen şifre yalnızca hesap ilk kez
oluşturulurken terminale yazdırılır.
"""
import os
import secrets

SOFORLER = [
    ("Ahmet", "Yılmaz", "ahmet", "34 ABC 001"),
    ("Mehmet", "Kaya", "mehmet", "06 XYZ 999"),
]

DEMO_SIFRE = os.environ.get("DEMO_SIFRE") or secrets.token_urlsafe(9)
ADMIN_SIFRE = os.environ.get("ADMIN_SIFRE") or secrets.token_urlsafe(9)


def duyur(kullanici_adi: str, sifre: str) -> None:
    print(f"[DEMO] Hesap oluşturuldu -> kullanıcı: {kullanici_adi} | şifre: {sifre}", flush=True)
