import os
import secrets

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    # Anahtar tanımlı değilse her başlatmada rastgele üretilir (oturumlar sıfırlanır)
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'trustfleet.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024
