from flask import render_template, flash, redirect, url_for, request, session
from flask_login import current_user, login_user, logout_user
from urllib.parse import urlsplit
from functools import wraps
import secrets
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from app import db
from app.auth import bp
from app.forms import LoginForm, YolcuSorguForm
from app.models import Sofor, Yolcu

SIFIRLAMA_SURESI = timedelta(minutes=30)
SIFIRLAMA_MESAJI = ('Bu e-posta kayıtlıysa şifre sıfırlama linki oluşturuldu '
                    '(demo modunda sunucu terminaline yazdırılır, 30 dakika geçerlidir).')


def token_ata(kullanici):
    kullanici.reset_token = secrets.token_urlsafe(32)
    kullanici.reset_token_expiry = (datetime.now() + SIFIRLAMA_SURESI).isoformat()
    db.session.commit()
    return kullanici.reset_token


def token_sahibi(model, token):
    """Token'ın sahibini döndürür; token yoksa veya süresi geçtiyse None."""
    kullanici = db.session.scalar(db.select(model).filter_by(reset_token=token))
    if not kullanici or not kullanici.reset_token_expiry:
        return None
    if datetime.fromisoformat(kullanici.reset_token_expiry) < datetime.now():
        return None
    return kullanici


def guvenli_yol(yol):
    """Açık yönlendirmeyi önler: yalnızca site içi yollar kabul edilir."""
    return bool(yol) and yol.startswith('/') and not yol.startswith('//') and '\\' not in yol \
        and urlsplit(yol).netloc == ''


# Yolcu login_required decorator'ı
def yolcu_login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'yolcu_id' not in session:
            flash('Bu sayfayı görmek için lütfen yolcu girişi yapın.', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

@bp.route('/', methods=['GET', 'POST'])
@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin.admin_panel' if current_user.is_admin else 'main.index'))
    if 'yolcu_id' in session:
        return redirect(url_for('main.yolcu_plaka_sorgula'))
        
    form = LoginForm()
    yolcu_form = YolcuSorguForm()
    
    if request.method == 'POST' and request.form.get('login_type') == 'sofor':
        kadi = request.form.get('kullanici_adi', '').strip().lower()
        sifre = request.form.get('sifre', '')
        
        if not kadi or not sifre:
            flash('Lütfen kullanıcı adı ve şifre alanlarını doldurun.', 'danger')
            return redirect(url_for('auth.login'))
            
        user = db.session.scalar(db.select(Sofor).filter_by(kullanici_adi=kadi))
        if user is None or not user.check_password(sifre):
            flash('Geçersiz kullanıcı adı veya şifre.', 'danger')
            return redirect(url_for('auth.login'))
            
        login_user(user)
        next_page = request.args.get('next')
        if not guvenli_yol(next_page):
            next_page = url_for('main.index')
        return redirect(next_page)

    if request.method == 'POST' and request.form.get('login_type') == 'admin':
        kadi = request.form.get('kullanici_adi', '').strip().lower()
        yonetici = db.session.scalar(db.select(Sofor).filter_by(kullanici_adi=kadi))
        if yonetici and yonetici.is_admin and yonetici.check_password(request.form.get('sifre', '')):
            login_user(yonetici)
            return redirect(url_for('admin.admin_panel'))
        else:
            flash('Admin bilgileri hatalı')

    # Yolcu E-posta & Şifre Giriş Doğrulaması
    if request.method == 'POST' and request.form.get('login_type') == 'yolcu':
        email = request.form.get('yolcu_email')
        sifre = request.form.get('yolcu_sifre', '')
        
        yolcu = db.session.scalar(db.select(Yolcu).filter_by(email=email))
        if yolcu is None or not yolcu.check_password(sifre):
            flash('Geçersiz e-posta veya şifre', 'danger')
            return redirect(url_for('auth.login'))
            
        session['yolcu_id'] = yolcu.id
        session['yolcu_email'] = yolcu.email
        session['yolcu_ad'] = yolcu.ad_soyad
        
        flash(f'Hoş geldiniz, {yolcu.ad_soyad}!', 'success')
        return redirect(url_for('main.yolcu_plaka_sorgula'))
            
    return render_template('login.html', title='Giriş', form=form, yolcu_form=yolcu_form)

@bp.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('auth.login'))

@bp.route('/yolcu_logout')
def yolcu_logout():
    session.pop('yolcu_id', None)
    session.pop('yolcu_email', None)
    session.pop('yolcu_ad', None)
    flash('Yolcu oturumu başarıyla kapatıldı.', 'success')
    return redirect(url_for('auth.login'))

@bp.route('/yolcu_kayit', methods=['GET', 'POST'])
def yolcu_kayit():
    if 'yolcu_id' in session:
        return redirect(url_for('main.yolcu_plaka_sorgula'))
        
    if request.method == 'POST':
        ad_soyad = request.form.get('ad_soyad')
        email = request.form.get('email')
        sifre = request.form.get('sifre')
        
        if not ad_soyad or not email or not sifre:
            flash('Lütfen tüm alanları doldurun.', 'danger')
            return redirect(url_for('auth.yolcu_kayit'))
            
        existing = db.session.scalar(db.select(Yolcu).filter_by(email=email))
        if existing:
            flash('Bu e-posta adresiyle zaten kayıt yapılmış.', 'danger')
            return redirect(url_for('auth.yolcu_kayit'))
            
        sifre_hash = generate_password_hash(sifre)
        yolcu = Yolcu(ad_soyad=ad_soyad, email=email, sifre_hash=sifre_hash)
        db.session.add(yolcu)
        db.session.commit()
        
        flash('Kaydınız başarıyla tamamlandı! Şimdi giriş yapabilirsiniz.', 'success')
        return redirect(url_for('auth.login'))
        
    return render_template('yolcu_kayit.html', title='Yolcu Kayıt')

@bp.route('/sofor_kayit', methods=['GET', 'POST'])
def sofor_kayit():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
        
    if request.method == 'POST':
        ad = request.form.get('ad')
        soyad = request.form.get('soyad')
        email = request.form.get('email', '').strip().lower()
        kullanici_adi = request.form.get('kullanici_adi', '').strip().lower()
        sifre = request.form.get('sifre')
        
        if not ad or not soyad or not email or not kullanici_adi or not sifre:
            flash('Lütfen tüm alanları doldurun.', 'danger')
            return redirect(url_for('auth.sofor_kayit'))
            
        existing_username = db.session.scalar(db.select(Sofor).filter_by(kullanici_adi=kullanici_adi))
        if existing_username:
            flash('Bu kullanıcı adı zaten alınmış.', 'danger')
            return redirect(url_for('auth.sofor_kayit'))
            
        existing_email = db.session.scalar(db.select(Sofor).filter_by(email=email))
        if existing_email:
            flash('Bu e-posta adresiyle zaten şoför kaydı yapılmış.', 'danger')
            return redirect(url_for('auth.sofor_kayit'))
            
        sifre_hash = generate_password_hash(sifre)
        # Yeni şoför plakasız (boş string) olarak kaydedilir
        sofor = Sofor(ad=ad, soyad=soyad, email=email, kullanici_adi=kullanici_adi, arac_plaka="", sifre_hash=sifre_hash)
        db.session.add(sofor)
        db.session.commit()
        
        flash('Şoför kaydınız başarıyla tamamlandı! Şimdi giriş yapabilirsiniz.', 'success')
        return redirect(url_for('auth.login'))
        
    return render_template('sofor_kayit.html', title='Şoför Kayıt')

@bp.route('/sofor_sifre_sifirla', methods=['GET', 'POST'])
def sofor_sifre_sifirla():
    if request.method == 'POST':
        email = request.form.get('email')
        sofor = db.session.scalar(db.select(Sofor).filter_by(email=email))
        
        if sofor:
            token = token_ata(sofor)
            
            reset_url = url_for('auth.sofor_sifre_yenile', token=token, _external=True)
            print("\n" + "="*80)
            print("[AKADEMIK/DEMO ŞOFÖR SIFRE SIFIRLAMA E-POSTASI]")
            print(f"Alici: {sofor.ad} {sofor.soyad} ({email})")
            print(f"Sifre Sifirlama Linki: {reset_url}")
            print("="*80 + "\n")

        # Hesabın var olup olmadığı belli edilmez
        flash(SIFIRLAMA_MESAJI, 'success')
        return render_template('sofor_sifre_sifirla.html', title='Şoför Şifre Sıfırlama', email_sent=True)
            
    return render_template('sofor_sifre_sifirla.html', title='Şoför Şifre Sıfırlama', email_sent=False)

@bp.route('/sofor_sifre_yenile/<token>', methods=['GET', 'POST'])
def sofor_sifre_yenile(token):
    sofor = token_sahibi(Sofor, token)
    if not sofor:
        flash('Geçersiz veya süresi dolmuş sıfırlama token\'ı.', 'danger')
        return redirect(url_for('auth.login'))
        
    if request.method == 'POST':
        yeni_sifre = request.form.get('sifre')
        if not yeni_sifre:
            flash('Lütfen geçerli bir şifre girin.', 'danger')
            return redirect(url_for('auth.sofor_sifre_yenile', token=token))
            
        sofor.sifre_hash = generate_password_hash(yeni_sifre)
        sofor.reset_token = sofor.reset_token_expiry = None
        db.session.commit()
        
        flash('Şifreniz başarıyla güncellendi! Yeni şifrenizle giriş yapabilirsiniz.', 'success')
        return redirect(url_for('auth.login'))
        
    return render_template('sofor_sifre_yenile.html', title='Yeni Şifre Belirle', token=token)

@bp.route('/yolcu_sifre_sifirla', methods=['GET', 'POST'])
def yolcu_sifre_sifirla():
    if request.method == 'POST':
        email = request.form.get('email')
        yolcu = db.session.scalar(db.select(Yolcu).filter_by(email=email))
        
        if yolcu:
            token = token_ata(yolcu)
            
            # Akademik/Demo Modunda Linki Konsola Yazdır
            reset_url = url_for('auth.yolcu_sifre_yenile', token=token, _external=True)
            print("\n" + "="*80)
            print("[AKADEMIK/DEMO SIFRE SIFIRLAMA E-POSTASI]")
            print(f"Alici: {yolcu.ad_soyad} ({email})")
            print(f"Sifre Sifirlama Linki: {reset_url}")
            print("="*80 + "\n")

        # Hesabın var olup olmadığı belli edilmez
        flash(SIFIRLAMA_MESAJI, 'success')
        return render_template('yolcu_sifre_sifirla.html', title='Şifre Sıfırlama', email_sent=True)
            
    return render_template('yolcu_sifre_sifirla.html', title='Şifre Sıfırlama', email_sent=False)

@bp.route('/yolcu_sifre_yenile/<token>', methods=['GET', 'POST'])
def yolcu_sifre_yenile(token):
    yolcu = token_sahibi(Yolcu, token)
    if not yolcu:
        flash('Geçersiz veya süresi dolmuş sıfırlama token\'ı.', 'danger')
        return redirect(url_for('auth.login'))
        
    if request.method == 'POST':
        yeni_sifre = request.form.get('sifre')
        if not yeni_sifre:
            flash('Lütfen geçerli bir şifre girin.', 'danger')
            return redirect(url_for('auth.yolcu_sifre_yenile', token=token))
            
        yolcu.sifre_hash = generate_password_hash(yeni_sifre)
        yolcu.reset_token = yolcu.reset_token_expiry = None
        db.session.commit()
        
        flash('Şifreniz başarıyla güncellendi! Yeni şifrenizle giriş yapabilirsiniz.', 'success')
        return redirect(url_for('auth.login'))
        
    return render_template('yolcu_sifre_yenile.html', title='Yeni Şifre Belirle', token=token)

