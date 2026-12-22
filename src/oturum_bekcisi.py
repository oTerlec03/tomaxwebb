from __future__ import annotations
from os import getenv as _release_env

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _find_data_file():


    try:
        script_path = Path(__file__).resolve()
        candidate = script_path.parent.parent / "data" / "otogiris.json"
        if candidate.exists():
            return candidate
    except Exception:
        pass


    candidate = Path(r".\data\otogiris.json")
    if candidate.exists():
        return candidate


    candidate = Path.cwd() / "data" / "otogiris.json"
    if candidate.exists():
        return candidate


    try:
        script_dir = Path(__file__).parent
        candidate = script_dir.parent / "data" / "otogiris.json"
        if candidate.exists():
            return candidate
    except Exception:
        pass


    return Path(r".\data\otogiris.json")

OTO_GIRIS_YOL = _find_data_file()


CDP = "http://127.0.0.1:9222"
CHROME = (os.environ.get("KOKPIT_CHROME")
          or r"C:\Program Files\Google\Chrome\Application\chrome.exe")

PROFIL = str(Path(__file__).resolve().parents[1] / "trendyol-browser" / "seller")


MARKETLER = {
    "hb": {
        "url": "https://merchant.hepsiburada.com/v2/dashboard",
        "giris_url": "https://merchant.hepsiburada.com/v2/auth",
        "cookie": "t_token",


        "oto_doldur": True,


        "email_aday": ['input#username', 'input[id=username]',
                       'input[placeholder*="e-posta" i]', 'input[placeholder*=eposta i]',
                       'input[type=email]', 'input[name*=mail]', 'input[id*=mail]'],
        "sifre_aday": ['input[type=password]'],
        "buton_metin": ["Giriş Yap", "Giriş yap", "Giriş", "Login"],
    },
    "ty": {
        "url": "https://partner.trendyol.com/",
        "giris_url": "https://partner.trendyol.com/auth/login",
        "cookie": "auth_token",


        "email_aday": ['input[name=email]', 'input[type=email]', 'input[placeholder*=mail i]'],
        "sifre_aday": ['input[type=password]'],
        "buton_metin": ["Giriş Yap", "Giriş yap", "Giriş"],

        "sms_numara_ipucu": ("trendyol",),
    },
    "id": {


        "url": "https://satici.idefix.com/",
        "giris_url": "https://satici.idefix.com/auth/login",
        "token_js": ("(()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');"
                     "return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})()"),
        "email_aday": ['input[name=email]', 'input[type=email]'],
        "sifre_aday": ['input[name=password]', 'input[type=password]'],
        "buton_metin": ["Devam et"],


        "sms_numara_ipucu": ("idefix", _release_env("KOKPIT_IDEFIX_SMS_HINT", '')),


        "dogrula_js": ("(async()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');"
                       "const a=JSON.parse(o.auth||'{}');const tok=a.token||'';const vid=((a.user||{}).vendor||{}).id;"
                       "if(!tok||!vid)return 'token_yok';"
                       "const r=await fetch('https://mcapi.idefix.com/pim/'+vid+'/check-new-tickets',{headers:{token:tok,accept:'application/json'}});"
                       "return r.status===401?'kapali':(r.status<500?'acik':'belirsiz');}catch(e){return 'belirsiz';}})()"),
    },
    "n11": {


        "url": "https://so.n11.com/selleroffice/app/main",
        "giris_url": "https://so.n11.com/selleroffice/login?returnUrl=%2Fselleroffice%2Fapp%2Fmain",


        "cookie": "so_auth_cookie",
        "email_aday": ['input#login-username', 'input[id="login-username"]', 'input[name="username"]', 'input[name="userName"]', 'input[name="kullaniciAdi"]', 'input[name="kullanici"]', 'input[type=text]', 'input[placeholder*="Kullanıcı" i]', 'input[placeholder*="kullanıcı" i]', 'input[placeholder*="E-posta" i]', 'input[placeholder*="e-posta" i]', 'input[placeholder*="Email" i]', 'input[placeholder*="email" i]', 'input[placeholder*="Kullanıcı adı" i]', 'input[placeholder*="kullanıcı adı" i]'],
        "sifre_aday": ['input#login-password', 'input[id="login-password"]', 'input[type=password]'],
        "buton_metin": ["Giriş Yap", "Giriş"],
        "sms_numara_ipucu": "n11",


        "otp_aday": ['input[type="tel"]', 'input[name^="otp"]', 'input[id^="otp"]'],
    },
    "paz": {


        "url": "https://isortagim.pazarama.com/",
        "giris_url": _release_env("KOKPIT_PAZARAMA_LOGIN_URL", 'https://isortagimgiris.pazarama.com/Account/Login'),
        "cookie": ".AspNetCore.Cookies",
        "email_aday": ['input#Username', 'input[name="Username"]', 'input[type=email]', 'input[placeholder*="E-posta" i]', 'input[placeholder*="e-posta" i]'],
        "sifre_aday": ['input#Password', 'input[name="Password"]', 'input[type=password]'],
        "buton_metin": ["Giriş", "Giriş Yap"],

        "sms_numara_ipucu": "pazarama",


        "otp_aday": ['#otp-modal #otp-input input:not(#otp-value)'],
        "telefon_ipucu": "0154",
    },
    "ptt": {


        "url": "https://merchant.pttavm.com/",
        "giris_url": "https://merchant.pttavm.com/magaza-giris",


        "cookie": "",
        "email_aday": ['input[name="email"]', 'input[type=email]'],
        "sifre_aday": ['input[name="password"]', 'input[type=password]'],
        "buton_metin": ["Giriş Yap"],


        "sms_numara_ipucu": ("ptt", _release_env("KOKPIT_PTT_SMS_HINT", '')),
        "sms_metin_sart": ("dogrulama kodu", "doğrulama kodu"),
    },
    "koc": {


        "url": "https://koctas.mirakl.net/",
        "giris_url": "https://koctas.mirakl.net/",
        "cookie": "",
        "email_aday": ['input[type=email]', 'input[name=username]', 'input[name=email]', 'input#username',
                       'input[autocomplete=username]', 'input[id*=mail i]', 'input[name*=mail i]'],
        "sifre_aday": ['input[type=password]'],
        "buton_metin": ["Giriş yap", "Giriş Yap", "Log in", "Login", "Sign in", "Giriş"],
        "ileri_metin": ["Next", "İleri", "Devam", "Continue", "Devam et"],
        "kod_aday": ['input[name=code]', 'input#code', 'input[autocomplete=one-time-code]', 'input[inputmode=numeric]',
                     'input[name=otp]', 'input[name=verificationCode]', 'input[type=tel]'],
        "dogrula_metin": ["Doğrula", "Verify", "Confirm", "Onayla", "Continue", "Devam", "Giriş yap", "Gönder"],
        "hatirla_metin": ("30 gün", "30 g", "hatırla", "hatirla", "remember", "trust"),
    },
}


DURUM_YOL = ROOT / "data" / "oturum_durum.json"
OTO_KURAL = {"altyapi_bekle_sn": 120,
             "kademe_sn": [600, 1800, 3600, 7200, 14400],
             "sifre_hatali_bekle_sn": 6 * 3600,
             "captcha_bekle_sn": 6 * 3600,
             "kod_bekle_sn": 3600,
             "basari_sonrasi_min_sn": 180}


TY_KURAL = dict(OTO_KURAL, onay_bekle_sn=300)
HB_KURAL = dict(OTO_KURAL)
ID_KURAL = dict(OTO_KURAL)
_ID_OTP_BEKLE_SN = 150
N11_KURAL = dict(OTO_KURAL)
_N11_OTP_BEKLE_SN = 180
PAZ_KURAL = dict(OTO_KURAL)
_PAZ_OTP_BEKLE_SN = 180
_DURUM_KILIT = __import__("threading").RLock()


def durum_oku() -> dict:
    try:


        return json.loads(DURUM_YOL.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        _sessiz(e)
        return {}


def durum_yaz(market: str, **alan) -> dict:


    neden = alan.pop("_neden", None)
    gecis = None
    with _DURUM_KILIT:
        d = durum_oku()
        m = d.setdefault(market, {})
        if "durum" in alan:
            simdi = time.time()
            if alan["durum"] == "acik":


                alan.setdefault("takildi", "")
                if not m.get("oturumAcildi"):
                    bas = simdi
                    if m.get("durum") == "acik":
                        try:
                            bas = time.mktime(time.strptime(str(m.get("sonGiris") or ""), "%Y-%m-%d %H:%M"))
                        except (ValueError, OverflowError):
                            bas = simdi
                    alan.setdefault("oturumAcildi", bas)
                    gecis = ("acildi", {"onceki": ("açıktı — izleme yeni başladı" if m.get("durum") == "acik"
                                                   else (m.get("durum") or "kayıt yok"))})
            elif alan["durum"] != "altyapi_hata" and m.get("oturumAcildi"):
                gecis = ("dustu", {"omur_dk": _dk(simdi, m.get("oturumAcildi")),
                                   "son_dokunus_dk": _dk(simdi, m.get("sonVarlik")),
                                   "son_yenileme_dk": _dk(simdi, m.get("sonCanliTutma")),
                                   "yeni_durum": alan["durum"]})
                alan["oturumAcildi"] = 0
                alan.setdefault("dustuZaman", simdi)
        m.update(alan)
        m["guncelleme"] = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            DURUM_YOL.parent.mkdir(parents=True, exist_ok=True)
            DURUM_YOL.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            _sessiz(e)
    if gecis:
        olay_yaz(market, gecis[0], neden=neden or (
            "bekçi turunda fark edildi (oturum sunucu tarafında bitmiş)" if gecis[0] == "dustu" else None), **gecis[1])
    return m


def _hhmm(t: float) -> str:
    return time.strftime("%H:%M", time.localtime(t))


def _sure_metni(sn: float) -> str:

    sn = int(sn)
    if sn < 3600:
        return "%d dk" % max(1, round(sn / 60))
    return ("%d sa" % (sn // 3600)) if sn % 3600 == 0 else ("%.1f sa" % (sn / 3600)).replace(".", ",")


def _her(sn: float) -> str:

    sn = int(sn)
    return ("%d saatte bir" % (sn // 3600)) if sn >= 3600 and sn % 3600 == 0 else ("%d dakikada bir" % max(1, sn // 60))


def _deneme_plani(market: str, kural: dict, zorla: bool = False, simdi: float | None = None) -> dict:

    simdi = time.time() if simdi is None else simdi
    m = durum_oku().get(market) or {}

    def plan(izin, neden="", sonraki=0, sinif=""):
        return {"izin": bool(izin), "neden": neden, "sonraki": sonraki,
                "sonrakiSaat": _hhmm(sonraki) if sonraki else "şimdi", "sinif": sinif}

    def k(ad):
        return kural.get(ad, OTO_KURAL[ad]) if isinstance(kural, dict) else OTO_KURAL[ad]

    if zorla:

        return plan(True, sinif="elle")
    durum = str(m.get("durum") or "")
    son = float(m.get("sonDeneme") or 0)


    if (float(m.get("kimlikZaman") or 0) > float(m.get("denemeKimlikZaman") or 0)
            and durum not in ("captcha", "kod_istendi", "sms_kodsuz")):
        sa0, b0 = float(m.get("sonAltyapiHata") or 0), float(k("altyapi_bekle_sn"))
        if simdi - sa0 < b0:
            return plan(False, "altyapı hatası (Chrome / DNS) — deneme sayılmadı, %s'de yeniden" % _hhmm(sa0 + b0),
                        sa0 + b0, "altyapi")
        return plan(True, sinif="hemen")

    if durum == "sifre_hatali":
        bekle = float(k("sifre_hatali_bekle_sn"))
        if simdi - son < bekle:
            return plan(False, "şifre hatalı — hesap kilitlenmesin diye %s tek deneme; sonraki %s (Ayarlar → Auto Login'den "
                               "düzeltip 'Giriş Yap')" % (_her(bekle), _hhmm(son + bekle)), son + bekle, "dur_sifre")
    elif durum == "captcha":
        bekle = float(k("captcha_bekle_sn"))
        if simdi - son < bekle:
            return plan(False, "reCAPTCHA çıktı — %s bekleniyor; sonraki %s" % (_sure_metni(bekle), _hhmm(son + bekle)),
                        son + bekle, "dur_captcha")
    elif durum in ("sms_kodsuz", "kod_istendi"):
        bekle = float(k("kod_bekle_sn"))
        if simdi - son < bekle:
            return plan(False, "kod SMS'ten okunamadı — %s yeniden denenir (köprü / telefon kuralı düzelmiş olabilir); "
                               "sonraki %s" % (_her(bekle), _hhmm(son + bekle)), son + bekle, "dur_kod")

    sa = float(m.get("sonAltyapiHata") or 0)
    bekle = float(k("altyapi_bekle_sn"))
    if simdi - sa < bekle:
        return plan(False, "altyapı hatası (Chrome / DNS) — deneme sayılmadı, %s'de yeniden" % _hhmm(sa + bekle),
                    sa + bekle, "altyapi")

    ardisik = int(m.get("ardisikHata") or 0)
    if ardisik <= 0:
        sb = float(m.get("sonBasari") or 0)
        bekle = float(k("basari_sonrasi_min_sn"))
        if simdi - sb < bekle:
            return plan(False, "az önce giriş yapıldı (%s) — %s çırpınma koruması; sonraki %s"
                        % (_hhmm(sb), _sure_metni(bekle), _hhmm(sb + bekle)), sb + bekle, "cirpinma")
        return plan(True, sinif="hemen")

    kademe = list(k("kademe_sn") or OTO_KURAL["kademe_sn"])
    adim = min(ardisik, len(kademe))
    bekle = float(kademe[adim - 1])
    if simdi - son < bekle:
        return plan(False, "üst üste %d başarısız — %d. kademe (%s), %s sonrası yeniden denenecek"
                    % (ardisik, adim, _sure_metni(bekle), _hhmm(son + bekle)), son + bekle, "kademe")
    return plan(True, sinif="hemen")


def _deneme_izni(market: str, kural: dict, zorla: bool = False,
                 simdi: float | None = None) -> tuple[bool, str]:

    p = _deneme_plani(market, kural, zorla, simdi)
    return p["izin"], ("" if p["izin"] else p["neden"])


def deneme_plani_hepsi(simdi: float | None = None) -> dict:

    out = {}
    for mk, kural in _KURAL_HARITA.items():
        try:
            out[mk] = _deneme_plani(mk, kural, simdi=simdi)
        except Exception as e:
            _sessiz(e)
            out[mk] = {"izin": False, "neden": "plan hesaplanamadı: " + str(e)[:80], "sonraki": 0, "sonrakiSaat": "", "sinif": "hata"}
    return out


def ty_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("ty", TY_KURAL, zorla, simdi)


def hb_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("hb", HB_KURAL, zorla, simdi)


def id_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("id", ID_KURAL, zorla, simdi)


def n11_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("n11", N11_KURAL, zorla, simdi)


def paz_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("paz", PAZ_KURAL, zorla, simdi)


import re as _re
import threading as _threading

_GUNLUK_AZAMI = 120
_IZ_AG_AZAMI = 110
_IZ_YEREL = _threading.local()
_GUNLUK_KILIT = _threading.Lock()
_IZ_ALAN = {"ty": ("trendyol.com",), "hb": ("hepsiburada.com",), "id": ("idefix.com",),
            "n11": ("n11.com",), "paz": ("pazarama.com",), "ptt": ("pttavm.com",),
            "koc": ("mirakl.net",)}
_IZ_DOGRULAMA = ("recaptcha", "challenges.cloudflare.com", "hcaptcha", "turnstile")
_IZ_SON_ALTYAPI: dict = {}

_IZ_JSON_ANAHTAR = ("success", "issuccess", "succeeded", "ok", "messagecode", "message", "usermessage",
                    "errormessage", "error", "errorcode", "error_description", "errordescription", "code",
                    "status", "statuscode", "title", "detail", "reason", "description", "errors",
                    "resultcode", "resultmessage", "friendlymessage", "exceptionmessage")
_IZ_JSON_YASAK = ("token", "jwt", "secret", "password", "sifre", "cookie", "session", "authorization",
                  "otp", "pin", "key")
_IZ_HTML_HATA = _re.compile(
    r'<(div|span|p|li|label|small|strong)\b[^>]*\b(?:id|class)\s*=\s*"[^"]*'
    r'(?:error|hata|validation|alert|invalid|uyari|warning)[^"]*"[^>]*>(.*?)</\1>', _re.S | _re.I)
_IZ_FOTO_JS = r"""() => {
  const gor = e => { if (!e) return false; const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const kisa = (t, n) => String(t == null ? '' : t).replace(/\s+/g, ' ').trim().slice(0, n);
  const o = {yol: location.host + location.pathname, baslik: kisa(document.title, 60), hazir: document.readyState,
             gorunurluk: document.visibilityState};
  o.girdiler = [...document.querySelectorAll('input,select,textarea')].filter(gor).slice(0, 16).map(e => ({
    ad: kisa(e.name || e.id || e.getAttribute('placeholder') || e.type, 28), tip: e.type || e.tagName.toLowerCase(),
    uz: (e.type === 'checkbox' || e.type === 'radio') ? (e.checked ? 'işaretli' : 'boş') : String(e.value || '').length,
    pasif: !!e.disabled}));
  o.gizli = [...document.querySelectorAll('input[type=hidden]')].slice(0, 14)
    .map(e => kisa(e.name || e.id, 28) + ':' + String(e.value || '').length);
  o.dugmeler = [...document.querySelectorAll('button,input[type=submit],[role=button]')].filter(gor).slice(0, 12)
    .map(e => kisa(e.innerText || e.value || e.getAttribute('aria-label') || e.id, 26) + (e.disabled ? ' (pasif)' : ''));
  o.pencereler = [...document.querySelectorAll('[role=dialog],[aria-modal=true],.modal.show,.modal.in,.MuiDialog-root,.ant-modal-wrap')]
    .filter(gor).slice(0, 5).map(e => kisa(e.id || e.className, 40));
  const hs = '#ErrorMessage,#ErrorMessagePhone,#validErrorMessage,.validation-summary-errors,.field-validation-error,' +
    '.text-danger,.alert-danger,.alert-error,[role=alert],[class*=error i],[class*=hata i],[id*=error i],' +
    '.invalid-feedback,.Toastify__toast,.ant-message-notice,.el-message';
  o.hatalar = [...new Set([...document.querySelectorAll(hs)].filter(gor).map(e => kisa(e.innerText, 150)).filter(Boolean))].slice(0, 4);
  o.dogrulama = [...document.querySelectorAll('iframe')]
    .filter(f => /recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha/i.test((f.src || '') + ' ' + (f.title || '')))
    .slice(0, 6).map(f => { const r = f.getBoundingClientRect();
      const ad = /bframe/.test(f.src) ? 'recaptcha-soru' : /recaptcha/.test(f.src) ? 'recaptcha'
        : /cloudflare|turnstile/.test(f.src) ? 'turnstile' : 'captcha';
      return ad + ':' + (gor(f) ? Math.round(r.width) + 'x' + Math.round(r.height) : 'gizli'); });
  const ts = document.querySelector('[name="cf-turnstile-response"]'); if (ts) o.turnstileJetonUz = (ts.value || '').length;
  const gr = document.querySelector('[name="g-recaptcha-response"]'); if (gr) o.recaptchaJetonUz = (gr.value || '').length;
  o.metin = kisa(document.body ? document.body.innerText : '', 260);
  return o;
}"""


def _gunluk_yol() -> Path:
    return DURUM_YOL.parent / "oturum_giris_gunlugu.jsonl"


def _maske(deger, azami: int = 160) -> str:

    try:
        s = _re.sub(r"\s+", " ", str("" if deger is None else deger)).strip()
        s = _re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "<e-posta>", s)
        s = _re.sub(r"[A-Za-z0-9_\-+/=%]{32,}", "<uzun>", s)
        s = _re.sub(r"(?<![A-Za-z0-9.])\d{4,}(?![A-Za-z0-9])", "####", s)
        return s[:azami]
    except Exception as e:
        _sessiz(e)
        return ""


def _adres_kisa(url) -> str:

    try:
        from urllib.parse import urlparse
        u = urlparse(str(url or ""))
        yol = _re.sub(r"[A-Za-z0-9_\-]{24,}", "<uzun>", u.path or "")
        yol = _re.sub(r"(?<![A-Za-z0-9])\d{6,}(?![A-Za-z0-9])", "####", yol)
        return ((u.netloc + yol) or "?")[:120] + ("?…" if u.query else "")
    except Exception as e:
        _sessiz(e)
        return "?"


def _iz_temizle(v, derinlik: int = 0):
    if isinstance(v, bool) or v is None or isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        return _maske(v, 280)
    if derinlik >= 3:
        return _maske(v, 80)
    if isinstance(v, dict):
        return {str(k)[:24]: _iz_temizle(x, derinlik + 1) for k, x in list(v.items())[:24]}
    if isinstance(v, (list, tuple)):
        return [_iz_temizle(x, derinlik + 1) for x in list(v)[:18]]
    return _maske(v, 80)


class _GirisIzi:

    def __init__(self, market: str, zorla: bool = False):
        self.market, self.zorla = market, bool(zorla)
        self.t0 = time.time()
        self.adimlar: list = []
        self.ag: list = []
        self.konsol: list = []
        self.sayfa = None
        self.dinleyici: list = []
        self.basilan = 0
        self.govde = 0

    def sn(self) -> float:
        return round(time.time() - self.t0, 1)

    def satir(self, metin: str) -> None:
        if self.basilan < 90:
            self.basilan += 1
            print(f"[giris:{self.market}] +{self.sn():5.1f}s {metin}", flush=True)


def _iz_aktif():
    return getattr(_IZ_YEREL, "iz", None)


def _iz_foto(sayfa) -> dict:

    try:
        foto = sayfa.evaluate(_IZ_FOTO_JS)
        if not isinstance(foto, dict):
            return {"okunamadi": "sayfa durumu alınamadı", "yol": _adres_kisa(getattr(sayfa, "url", ""))}
        return _iz_temizle(foto)
    except Exception as e:
        return {"okunamadi": _maske(str(e), 120), "yol": _adres_kisa(getattr(sayfa, "url", ""))}


def _iz_foto_ozet(foto: dict) -> str:
    p = []
    if foto.get("okunamadi"):
        p.append("sayfa okunamadı: " + str(foto["okunamadi"]))
    if foto.get("yol"):
        p.append("sayfa=" + str(foto["yol"]))
    if foto.get("pencereler"):
        p.append("pencere=" + ",".join(map(str, foto["pencereler"])))
    if foto.get("hatalar"):
        p.append("HATA=" + " / ".join(map(str, foto["hatalar"])))
    if foto.get("dogrulama"):
        p.append("doğrulama=" + ",".join(map(str, foto["dogrulama"])))
    return " | ".join(p)[:420]


def _iz(adim: str, sayfa=None, **ayrinti) -> None:

    iz = _iz_aktif()
    if iz is None:
        return
    try:
        kayit = {"t": iz.sn(), "adim": _maske(adim, 140)}
        for k, v in ayrinti.items():
            if k == "gonderen":
                kayit[k] = " ".join(str(v or "").split())[:20]
            else:
                kayit[k] = _iz_temizle(v)
        ozet = ""
        if sayfa is not None:
            kayit["sayfa"] = _iz_foto(sayfa)
            ozet = _iz_foto_ozet(kayit["sayfa"])
        iz.adimlar.append(kayit)
        ek = " ".join(f"{k}={kayit[k]}" for k in ayrinti)
        iz.satir(kayit["adim"] + (f" | {ek}" if ek else "") + (f" | {ozet}" if ozet else ""))
    except Exception as e:
        _sessiz(e)


def _iz_hata_alani(x, derinlik: int = 0):

    if isinstance(x, str):
        return _maske(x, 160)
    if isinstance(x, list):
        return [y for y in (_iz_hata_alani(v, derinlik + 1) for v in x[:6]) if y]
    if isinstance(x, dict) and derinlik < 2:
        o = {}
        for k, v in list(x.items())[:12]:
            ka = str(k).lower()
            if any(y in ka for y in _IZ_JSON_YASAK):
                continue
            if isinstance(v, list) and all(isinstance(i, str) for i in v):
                o[str(k)[:24]] = [_maske(i, 160) for i in v[:4]]
            elif ka in _IZ_JSON_ANAHTAR and isinstance(v, str):
                o[str(k)[:24]] = _maske(v, 160)
            elif ka in _IZ_JSON_ANAHTAR and isinstance(v, (bool, int)) and not isinstance(v, str):
                o[str(k)[:24]] = v if isinstance(v, bool) or abs(v) < 100000 else "####"
        return o
    return None


def _iz_json_ozet(metin: str) -> dict:

    try:
        v = json.loads(metin)
    except (ValueError, TypeError):
        return {}
    out: dict = {}

    def _al(d: dict, on: str = "") -> None:
        for k, x in d.items():
            ka = str(k).lower()
            if ka not in _IZ_JSON_ANAHTAR or any(y in ka for y in _IZ_JSON_YASAK):
                continue
            ad = on + str(k)[:24]
            if isinstance(x, bool) or x is None:
                out[ad] = x
            elif isinstance(x, (int, float)):
                out[ad] = x if abs(x) < 100000 else "####"
            elif isinstance(x, str):
                if ka == "code" and len(x) > 24:
                    continue
                out[ad] = _maske(x, 160)
            elif isinstance(x, list) or (ka == "errors" and isinstance(x, dict)):
                h = _iz_hata_alani(x)
                if h:
                    out[ad] = h
    if isinstance(v, dict):
        _al(v)
        for alt in ("error", "result", "meta"):
            if isinstance(v.get(alt), dict):
                _al(v[alt], alt + ".")
        if isinstance(v.get("data"), dict):
            out["data.alanlar"] = sorted(str(k)[:24] for k in v["data"])[:12]
    return out


def _iz_html_ileti(metin: str) -> list:

    out = []
    try:
        for m in _IZ_HTML_HATA.finditer(str(metin or "")[:400000]):
            t = _maske(_re.sub(r"<[^>]+>", " ", m.group(2)), 200)
            if t and t not in out:
                out.append(t)
            if len(out) >= 5:
                break
    except Exception as e:
        _sessiz(e)
    return out


def _iz_ag_bagla(sayfa) -> None:

    iz = _iz_aktif()
    if iz is None or sayfa is None or not hasattr(sayfa, "on"):
        return
    from urllib.parse import urlparse
    alanlar = _IZ_ALAN.get(iz.market, ())
    iz.sayfa = sayfa

    def _yanit(r):
        try:
            if len(iz.ag) >= _IZ_AG_AZAMI:
                return
            istek = r.request
            tip, url, durum = istek.resource_type, r.url, int(r.status)
            host = urlparse(url).netloc
            bizim = any(host == a or host.endswith("." + a) for a in alanlar)
            dogrulama = any(a in url for a in _IZ_DOGRULAMA)
            ana = tip in ("document", "xhr", "fetch")
            if not ((bizim and (ana or durum >= 400)) or (dogrulama and ana)):
                return
            k = {"t": iz.sn(), "yontem": istek.method, "adres": _adres_kisa(url), "durum": durum, "tip": tip}
            if dogrulama and not bizim:
                k["dogrulama"] = True
            if 300 <= durum < 400:
                k["yon"] = _adres_kisa((r.headers or {}).get("location") or "")
            iz.ag.append(k)
            if bizim and ana and durum not in (204, 301, 302, 303, 304, 307, 308) and iz.govde < 45:
                tur = str((r.headers or {}).get("content-type") or "").lower()
                boyut = int((r.headers or {}).get("content-length") or 0)
                if boyut <= 400000 and ("json" in tur or (tip == "document" and (istek.method != "GET" or durum >= 400))):
                    iz.govde += 1
                    try:
                        govde = r.text()
                    except Exception as _ge:
                        govde = ""
                        k["govde"] = "okunamadı: " + _maske(str(_ge), 70)
                    if govde and "json" in tur:
                        ozet = _iz_json_ozet(govde)
                        if ozet:
                            k["yanit"] = ozet
                    elif govde:
                        ileti = _iz_html_ileti(govde)
                        if ileti:
                            k["sunucu_iletisi"] = ileti
                        if tip == "document" and istek.method == "POST" and durum == 200:
                            k["geri_dondu"] = True
            if istek.method != "GET" or durum >= 400 or k.get("sunucu_iletisi"):
                iz.satir("ağ " + _iz_ag_metni(k))
        except Exception as e:
            _sessiz(e)

    def _basarisiz(istek):
        try:
            if len(iz.ag) >= _IZ_AG_AZAMI or istek.resource_type not in ("document", "xhr", "fetch"):
                return
            host = urlparse(istek.url).netloc
            if not any(host == a or host.endswith("." + a) for a in alanlar):
                return
            k = {"t": iz.sn(), "yontem": istek.method, "adres": _adres_kisa(istek.url),
                 "hata": _maske(str(istek.failure or "istek tamamlanamadı"), 90), "tip": istek.resource_type}
            iz.ag.append(k)
            iz.satir("ağ " + _iz_ag_metni(k))
        except Exception as e:
            _sessiz(e)

    def _konsol(m):
        try:
            if m.type == "error" and len(iz.konsol) < 12:
                iz.konsol.append({"t": iz.sn(), "metin": _maske(m.text, 170)})
        except Exception as e:
            _sessiz(e)

    def _sayfa_hatasi(h):
        try:
            if len(iz.konsol) < 12:
                iz.konsol.append({"t": iz.sn(), "metin": "betik hatası: " + _maske(str(h), 150)})
        except Exception as e:
            _sessiz(e)

    for olay, isleyici in (("response", _yanit), ("requestfailed", _basarisiz),
                           ("console", _konsol), ("pageerror", _sayfa_hatasi)):
        try:
            sayfa.on(olay, isleyici)
            iz.dinleyici.append((olay, isleyici))
        except Exception as e:
            _sessiz(e)


def _iz_ag_metni(k: dict) -> str:
    p = f'{k.get("yontem", "")} {k.get("adres", "")} → {k.get("durum", k.get("hata", "?"))}'
    if k.get("yon"):
        p += " ⇒ " + str(k["yon"])
    if k.get("yanit"):
        p += " " + json.dumps(k["yanit"], ensure_ascii=False)[:230]
    if k.get("geri_dondu"):
        p += " (form gönderildi, sunucu aynı sayfayı geri döndürdü)"
    if k.get("sunucu_iletisi"):
        p += " SUNUCU İLETİSİ: " + " / ".join(k["sunucu_iletisi"])[:230]
    if k.get("govde"):
        p += " [yanıt gövdesi " + str(k["govde"])[:60] + "]"
    return p


def _iz_ag_kotu(k: dict) -> bool:
    y = k.get("yanit") if isinstance(k.get("yanit"), dict) else {}
    return bool(k.get("hata") or k.get("sunucu_iletisi") or k.get("geri_dondu")
                or (int(k.get("durum") or 0) >= 400 and not k.get("dogrulama"))
                or any(y.get(a) is False for a in ("success", "isSuccess", "succeeded", "ok")))


def _iz_cerez_adlari(sayfa, market: str) -> list:

    try:
        atla = ("_ga", "_gid", "_gcl", "_fbp", "__cf", "_cf", "__dn", "_dd", "Optanon", "_hj", "_tt",
                "_clck", "_clsk", "AMP_", "ajs_", "_ym", "_uet")
        alanlar = _IZ_ALAN.get(market, ())
        return sorted({str(c.get("name") or "")[:40] for c in sayfa.context.cookies()
                       if any(a in str(c.get("domain") or "") for a in alanlar)
                       and not str(c.get("name") or "").startswith(atla)})[:30]
    except Exception as e:
        _sessiz(e)
        return []


def _iz_takildi(iz) -> str:

    parca = []
    try:

        adimlar = [a for a in iz.adimlar if not str(a.get("adim") or "").startswith(
            ("giriş akışı bitti", "oturum bekleniyor", "sonuç bekleniyor"))]
        if adimlar:
            parca.append("son adım: " + str(adimlar[-1].get("adim")))
        foto = next((a["sayfa"] for a in reversed(iz.adimlar) if isinstance(a.get("sayfa"), dict)), {})
        if foto.get("hatalar"):
            parca.append("sayfadaki hata: " + str(foto["hatalar"][0]))
        if any(str(d).startswith("recaptcha-soru") and not str(d).endswith("gizli") for d in foto.get("dogrulama") or []):
            parca.append("görünür reCAPTCHA sorusu açık")

        acik = [k for k in iz.ag if k.get("sunucu_iletisi") or k.get("geri_dondu")
                or any((k.get("yanit") or {}).get(a) is False for a in ("success", "isSuccess", "succeeded", "ok"))]
        kotu = acik or [k for k in iz.ag if _iz_ag_kotu(k)]
        if kotu:
            parca.append("sunucu: " + _iz_ag_metni(kotu[-1]))
    except Exception as e:
        _sessiz(e)
    return " · ".join(parca)[:420]


def _gunluk_ekle(kayit: dict) -> None:
    with _GUNLUK_KILIT:
        try:
            yol = _gunluk_yol()
            yol.parent.mkdir(parents=True, exist_ok=True)
            satirlar = yol.read_text(encoding="utf-8").splitlines() if yol.exists() else []
            satirlar.append(json.dumps(kayit, ensure_ascii=False))
            gecici = yol.with_name(yol.name + ".tmp")
            gecici.write_text("\n".join(s for s in satirlar[-_GUNLUK_AZAMI:] if s.strip()) + "\n", encoding="utf-8")
            os.replace(gecici, yol)
        except Exception as e:
            _sessiz(e)


def gunluk_oku(market: str = "", adet: int = 8) -> list:

    out: list = []
    try:
        yol = _gunluk_yol()
        if not yol.exists():
            return out
        azami = max(1, min(int(adet or 8), 40))
        for satir in reversed(yol.read_text(encoding="utf-8").splitlines()):
            if not satir.strip():
                continue
            try:
                k = json.loads(satir)
            except ValueError:
                continue
            if market and k.get("market") != market:
                continue
            out.append(k)
            if len(out) >= azami:
                break
    except Exception as e:
        _sessiz(e)
    return out


def _izli_giris(market: str, giris, sayfa, kim: dict, zorla: bool = False) -> str:

    iz = _GirisIzi(market, zorla)
    _IZ_YEREL.iz = iz
    try:
        iz.satir("deneme başladı (" + ("elle tetiklendi" if zorla else "otomatik") + ")")
        _iz_ag_bagla(sayfa)
        _iz("başlangıç: sayfanın hâli", sayfa)
    except Exception as e:
        _sessiz(e)
    try:
        sonuc = giris(sayfa, kim)
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    try:
        _iz("giriş akışı bitti: " + str(sonuc).split(":")[0], sayfa, cerezler=_iz_cerez_adlari(sayfa, market))
        for olay, isleyici in iz.dinleyici:
            try:
                sayfa.remove_listener(olay, isleyici)
            except Exception as e:
                _sessiz(e)
        basarili = sonuc == "giris_yapildi"
        takildi = "" if basarili else _iz_takildi(iz)
        zaman = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(iz.t0))
        _gunluk_ekle({"market": market, "zaman": zaman, "sure_sn": iz.sn(),
                      "tetik": "elle" if zorla else "otomatik", "sonuc": _maske(sonuc, 200),
                      "takildi": takildi, "adimlar": iz.adimlar, "ag": iz.ag, "konsol": iz.konsol})
        durum_yaz(market, takildi=takildi, sonDenemeZaman=zaman, sonDenemeSonuc=_maske(sonuc, 120))
        if basarili:
            _SON_EYLEM[market] = (time.time(), "giriş")
        olay_yaz(market, "giris_denemesi", sonuc=str(sonuc).split(":")[0], sure_sn=iz.sn(),
                 tetik="elle" if zorla else "otomatik", takildi=takildi[:200])
        iz.basilan = 0
        iz.satir(f"bitti: {_maske(sonuc, 120)} ({iz.sn()} sn)" + (f" — TAKILDI → {takildi}" if takildi else ""))
    except Exception as e:
        _sessiz(e)
    _IZ_YEREL.iz = None
    _IZ_YEREL.yazildi = True
    return sonuc


def _gunluk_kisa(market: str, sonuc) -> None:

    try:
        s = str(sonuc or "")
        if getattr(_IZ_YEREL, "yazildi", False):
            _IZ_YEREL.yazildi = False
            _IZ_SON_ALTYAPI.pop(market, None)
            return
        if not s.startswith("hata:"):
            _IZ_SON_ALTYAPI.pop(market, None)
            return
        if _IZ_SON_ALTYAPI.get(market) == s[:60]:
            return
        _IZ_SON_ALTYAPI[market] = s[:60]
        _gunluk_ekle({"market": market, "zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "sure_sn": 0,
                      "tetik": "otomatik", "sonuc": _maske(s, 200), "takildi": _altyapi_mesaj(s),
                      "adimlar": [{"t": 0, "adim": "giriş akışı BAŞLAYAMADI — " + _altyapi_mesaj(s)}],
                      "ag": [], "konsol": []})
    except Exception as e:
        _sessiz(e)


def _gorunur(sayfa, secici: str) -> bool:
    try:
        e = sayfa.query_selector(secici)
        return bool(e and e.is_visible())
    except Exception:
        return False


_KOD_ONAY_METIN = ("Doğrula", "Onayla", "Devam Et", "Devam et", "Devam", "Gönder", "Tamam")


def _kod_yaz(sayfa, secici: str, kod) -> int:

    kutular = []
    for el in sayfa.query_selector_all(secici):
        try:
            if el.is_visible():
                kutular.append(el)
        except Exception as _sh:
            _sessiz(_sh)
    if not kutular:
        return 0
    kod = str(kod)
    try:
        if len(kutular) == 1:
            kutular[0].click()
            kutular[0].type(kod, delay=80)
            return 1
        n = 0
        for i, ch in enumerate(kod):
            if i < len(kutular):
                kutular[i].click()
                kutular[i].type(ch, delay=80)
                n += 1
        return n
    except Exception as e:


        raise RuntimeError("kod yazılamadı: " + _maske(str(e).split("Call log")[0], 100)) from None


def _kod_onayla(sayfa, metinler=_KOD_ONAY_METIN) -> str:

    for metin in metinler:
        try:
            dugme = sayfa.query_selector(f'button:has-text("{metin}")')
            if dugme and dugme.is_visible() and dugme.is_enabled():
                dugme.click()
                return metin
        except Exception as _sh:
            _sessiz(_sh)
    return ""


def _ty_giris(sayfa, kim: dict, onay_bekle_sn: int | None = None, uyku=time.sleep) -> str:

    bilgi = MARKETLER["ty"]
    onay_bekle_sn = TY_KURAL["onay_bekle_sn"] if onay_bekle_sn is None else onay_bekle_sn
    bas_izi = _cerez_izi("ty", sayfa)
    try:
        if "/auth/login" not in (sayfa.url or ""):
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(3)
        if _gorunur(sayfa, "#onetrust-reject-all-handler"):
            sayfa.click("#onetrust-reject-all-handler")
            uyku(0.5)
        email = next((s for s in bilgi["email_aday"] if _gorunur(sayfa, s)), None)
        sifre = next((s for s in bilgi["sifre_aday"] if _gorunur(sayfa, s)), None)
        if not email or not sifre:
            return "form_yok"
        _iz("giriş formu bulundu", sayfa)
        sayfa.fill(email, str(kim["email"]))
        uyku(0.4)
        sayfa.fill(sifre, str(kim["sifre"]))
        uyku(0.4)
        try:
            kutu = sayfa.query_selector('input[type=checkbox]')
            if kutu and not kutu.is_checked():
                sayfa.click('text="Beni Hatırla"')
        except Exception as _sh:
            _sessiz(_sh)
        sms_istek_ani = time.time()
        sayfa.click('button[type=submit]:has-text("Giriş Yap")')
        durum_yaz("ty", durum="gonderildi")
        _iz("e-posta + şifre yazıldı, 'Giriş Yap' düğmesine basıldı")
        bildirildi = None
        tur = 0
        bitis = time.time() + onay_bekle_sn
        while time.time() < bitis:
            uyku(2)
            tur += 1
            if tur in (2, 5, 15, 45, 90, 140):
                _iz(f"sonuç bekleniyor ({tur * 2}. sn)", sayfa)
            if _giris_basarili("ty", sayfa, bas_izi):
                return "giris_yapildi"
            if (_gorunur(sayfa, 'iframe[src*="recaptcha/api2/bframe"]')
                    or _gorunur(sayfa, 'iframe[title*="reCAPTCHA" i][src*="bframe"]')):
                return "captcha"
            try:
                metin = (sayfa.inner_text("body") or "").lower()
            except Exception:
                metin = ""
            if any(k in metin for k in ("şifre hatalı", "hatalı şifre", "şifreniz hatalı",
                                        "e-posta veya şifre", "kullanıcı adı veya şifre")):
                return "sifre_hatali"
            if _gorunur(sayfa, "input.otp-input.active") and bildirildi != "kod":
                bildirildi = "kod"
                durum_yaz("ty", durum="kod_bekleniyor",
                          mesaj="SMS kodu bekleniyor (köprüden otomatik okunacak) — gelmezse kodu sunucudaki Chrome'a elle girin")
                _iz("Trendyol 6 haneli KOD istiyor", sayfa)


                kod = _sms_otp_bekle(ipucu=bilgi.get("sms_numara_ipucu") or "trendyol",
                                     bekle_sn=max(1, min(170, int(bitis - time.time()))), en_erken=sms_istek_ani,
                                     vazgec=lambda: _giris_basarili("ty", sayfa, bas_izi))
                if not kod and _giris_basarili("ty", sayfa, bas_izi):
                    return "giris_yapildi"
                if kod:
                    try:
                        n = _kod_yaz(sayfa, "input.otp-input", kod)
                        uyku(0.8)
                        onay = _kod_onayla(sayfa) if n else ""
                        _iz(f"kod {n} kutuya yazıldı" + (f", '{onay}' düğmesine basıldı" if onay else
                                                        " (onay düğmesi yok / etkin değil — sayfanın kendisi gönderir)"), sayfa)
                        if not n:
                            durum_yaz("ty", mesaj="Kod okundu ama kutuya yazılamadı — kodu sunucudaki Chrome'a elle girin")
                    except Exception as _sh:
                        _sessiz(_sh)
                        _iz(str(_sh)[:110], sayfa)
                        durum_yaz("ty", mesaj="Kod okundu ama yazılamadı — kodu sunucudaki Chrome'a elle girin")
                else:
                    durum_yaz("ty", mesaj="Kod SMS'i köprüye düşmedi — telefona gelen kodu sunucudaki Chrome'a elle girin")
            elif any(k in metin for k in ("bildirim", "onayla", "onaylayın", "uygulama")) \
                    and bildirildi is None:
                bildirildi = "onay"
                durum_yaz("ty", durum="onay_bekleniyor",
                          mesaj="Trendyol bildirimini telefondan onaylayın")
                _iz("Trendyol telefondan ONAY bekliyor", sayfa)
        return "onay_gelmedi"
    except Exception as e:
        return f"hata:{str(e)[:150]}"


def ty_oturum_sagla(zorla: bool = False) -> str:

    if not cdp_sagla():
        _altyapi_yaz("ty", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["ty"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sayfa = next((x for x in ctx.pages if _domain(x.url, bilgi["url"])), None)
            if not zorla and sayfa is not None and _oturum_var_mi("ty", sayfa):
                durum_yaz("ty", durum="acik", ardisikHata=0, mesaj="")
                _varlik_goster("ty", sayfa)
                br.close()
                return "zaten_acik"
            if not zorla and sayfa is not None and _cerez_araliginda("ty", sayfa):
                br.close()
                return "zaten_acik"
            izin, neden = ty_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("ty", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("ty")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("ty", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("ty")
            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
            except Exception as _sh:
                _sessiz(_sh)
            if _oturum_var_mi("ty", sayfa) and not (zorla and _giris_sayfasinda("ty", sayfa, _GIRIS_YON_BEKLE_SN)):
                durum_yaz("ty", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("ty")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("ty", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("ty")
            sonuc = _izli_giris("ty", _ty_giris, sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("ty", sonuc, _TY_MESAJ)
    print(f"[bekci] ty otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("ty", sonuc)
    return sonuc


def _insan_gibi_yaz(kutu_bulucu, metin, uyku=time.sleep, seciler=None) -> None:

    def _yaz(temizle=False):
        kutu = kutu_bulucu()
        if kutu is None:
            raise RuntimeError("kutu bulunamadi")
        kutu.click()
        if temizle:
            try:
                kutu.fill("")
            except Exception as _sh:
                _sessiz(_sh)
        try:
            kutu.press_sequentially(str(metin), delay=80)
        except (AttributeError, TypeError):
            for ch in str(metin):
                kutu.type(ch, delay=80)
    try:
        _yaz()
    except Exception as e:
        if "not attached" not in str(e):
            raise
        uyku(1.2)
        _yaz(temizle=True)


_HB_SIFRE_HATA_METIN = ("şifre hatalı", "hatalı şifre", "şifreniz hatalı", "e-posta adresi veya şifre", "e-posta veya şifre",
                        "kullanıcı adı veya şifre", "bilgileriniz eksik veya hatalı", "hesabı eşleştiremedik",
                        "bilgileriniz hatalı")
_HB_401_BEKLE_SN = 8


def _hb_giris(sayfa, kim: dict, uyku=time.sleep) -> str:

    bilgi = MARKETLER["hb"]
    bas_izi = _cerez_izi("hb", sayfa)
    auth_red: list = []

    def _auth_yanit(r):
        try:
            if "/v2/authenticate" in str(getattr(r, "url", "") or "") and int(getattr(r, "status", 0) or 0) == 401:
                auth_red.append(401)
        except Exception as _sh:
            _sessiz(_sh)
    try:
        sayfa.on("response", _auth_yanit)
    except Exception as _sh:
        _sessiz(_sh)

    def _kutu(seciler, bekle_sn=2):
        for _ in range(int(bekle_sn * 2)):
            for sec in seciler:
                try:
                    aday = sayfa.query_selector(sec)
                    if aday and aday.is_visible():
                        return aday
                except Exception as _sh:
                    _sessiz(_sh)
            uyku(0.5)
        return None

    def _gonder(kutu):
        for metin in bilgi["buton_metin"]:
            try:
                btn = sayfa.query_selector(f'button:has-text("{metin}")')
                if btn and btn.is_visible():
                    btn.click()
                    return
            except Exception as _sh:
                _sessiz(_sh)
        kutu.press("Enter")

    try:
        if "/v2/auth" not in (sayfa.url or ""):
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(3)
        email = _kutu(bilgi["email_aday"] + ['input[name=username]'], bekle_sn=4)
        if not email:
            return "form_yok"
        email_sec = bilgi["email_aday"] + ['input[name=username]']
        _iz("e-posta kutusu bulundu", sayfa)
        _insan_gibi_yaz(lambda: _kutu(email_sec, bekle_sn=1), kim["email"], uyku)
        uyku(0.9)
        email = _kutu(email_sec, bekle_sn=1) or email
        _gonder(email)
        _iz("e-posta yazıldı, 'Giriş yap' düğmesine basıldı")
        sifre = _kutu(bilgi["sifre_aday"], bekle_sn=8)
        _iz("şifre kutusu " + ("açıldı" if sifre else "AÇILMADI"), sayfa)
        if not sifre:
            return "form_yok"
        _insan_gibi_yaz(lambda: _kutu(bilgi["sifre_aday"], bekle_sn=1), kim["sifre"], uyku)
        uyku(0.8)
        sifre = _kutu(bilgi["sifre_aday"], bekle_sn=1) or sifre
        _gonder(sifre)
        _iz("şifre yazıldı, 'Giriş yap' düğmesine basıldı")
        ilk_401 = None
        for _tur in range(40 + _HB_401_BEKLE_SN):
            if _tur >= 40 and ilk_401 is None:
                break
            uyku(1)
            if _tur in (2, 6, 15, 30):
                _iz(f"oturum bekleniyor ({_tur + 1}. sn)", sayfa)
            if _giris_basarili("hb", sayfa, bas_izi):
                return "giris_yapildi"
            if (_gorunur(sayfa, 'iframe[src*="recaptcha/api2/bframe"]')
                    or _gorunur(sayfa, 'iframe[title*="reCAPTCHA" i][src*="bframe"]')):
                return "captcha"
            try:
                metin = (sayfa.inner_text("body") or "").lower()
            except Exception:
                metin = ""
            if any(k in metin for k in _HB_SIFRE_HATA_METIN):
                _iz("HB bilgileri reddetti (sayfadaki hata metni)")
                return "sifre_hatali"
            if auth_red and ilk_401 is None:
                ilk_401 = _tur
            if ilk_401 is not None and _tur - ilk_401 >= _HB_401_BEKLE_SN:
                _iz("HB /v2/authenticate 401 verdi ve oturum açılmadı — bilgiler reddedildi")
                return "sifre_hatali"
        return "oturum_kurulamadi"
    except Exception as e:
        return f"hata:{str(e)[:150]}"
    finally:
        try:
            sayfa.remove_listener("response", _auth_yanit)
        except Exception as _sh:
            _sessiz(_sh)


VARLIK_ARALIK_SN = {"hb": 600, "ty": 900, "id": 900, "paz": 900, "n11": 900, "ptt": 900, "koc": 900}

_NOTR_NOKTA_JS = """() => {
  const w = window.innerWidth, h = window.innerHeight, out = [];
  const etk = 'a,button,input,select,textarea,label,summary,option,[role=button],[role=link],' +
    '[role=menuitem],[role=tab],[role=checkbox],[role=switch],[role=option],[onclick],' +
    '[tabindex],[contenteditable=true],iframe,video,canvas,svg';
  for (let i = 0; i < 60 && out.length < 6; i++) {
    const x = Math.round(w * (0.12 + 0.76 * ((i * 37) % 100) / 100));
    const y = Math.round(h * (0.18 + 0.64 * ((i * 53) % 100) / 100));
    const e = document.elementFromPoint(x, y);
    if (!e || e.closest(etk)) continue;
    if (getComputedStyle(e).cursor === 'pointer') continue;
    out.push([x, y]);
  }
  return out;
}"""


def _varlik_goster(market: str, sayfa, simdi: float | None = None, uyku=time.sleep) -> int:

    import random
    try:
        aralik = int(VARLIK_ARALIK_SN.get(market) or 0)
        if not aralik or os.environ.get("KOKPIT_VARLIK") == "0":
            return 0
        simdi = time.time() if simdi is None else simdi
        m = durum_oku().get(market) or {}
        if simdi < float(m.get("sonrakiVarlik") or 0):
            return 0

        durum_yaz(market, sonrakiVarlik=simdi + aralik * random.uniform(0.75, 1.25))
        sayfa.bring_to_front()
        noktalar = sayfa.evaluate(_NOTR_NOKTA_JS) or []
        random.shuffle(noktalar)
        tik = 0
        for x, y in noktalar[:random.choice((1, 2))]:
            sayfa.mouse.move(x, y, steps=random.randint(6, 14))
            uyku(random.uniform(0.3, 0.9))
            sayfa.mouse.click(x, y)
            tik += 1
            uyku(random.uniform(0.6, 1.6))
        sayfa.mouse.wheel(0, 220)
        uyku(random.uniform(0.4, 0.9))
        sayfa.mouse.wheel(0, -220)
        durum_yaz(market, sonVarlik=simdi, sonVarlikTik=tik)

        _SON_EYLEM[market] = (time.time(), f"panele dokunuş ({tik} tık + kaydırma)")
        olay_yaz(market, "dokunus", tik=tik, cerez_bitis=_saat((_NABIZ.get(market) or {}).get("bitis")))
        print(f"[bekci] {market} varlık: {tik} tık + kaydırma", flush=True)
        return tik
    except Exception as e:
        _sessiz(e)
        return 0


def _hb_canli_tut(sayfa) -> None:

    try:
        _varlik_goster("hb", sayfa)
        saat = time.localtime().tm_hour
        if not (8 <= saat < 22):
            return
        m = durum_oku().get("hb") or {}
        if time.time() - float(m.get("sonCanliTutma") or 0) < 6 * 3600:
            return
        durum_yaz("hb", sonCanliTutma=time.time())
        sayfa.reload(wait_until="domcontentloaded", timeout=30000)
        print("[bekci] hb canli tutma: dashboard yenilendi", flush=True)
        _SON_EYLEM["hb"] = (time.time(), "canlı tutma (sayfa yenileme)")
        olay_yaz("hb", "yenileme", cerez_bitis=_saat((_NABIZ.get("hb") or {}).get("bitis")))
    except Exception as e:
        _sessiz(e)


def _n11_canli_tut(sayfa) -> None:

    try:
        _varlik_goster("n11", sayfa)
        saat = time.localtime().tm_hour
        if not (8 <= saat < 22):
            return
        m = durum_oku().get("n11") or {}
        if time.time() - float(m.get("sonCanliTutma") or 0) < 6 * 3600:
            return
        durum_yaz("n11", sonCanliTutma=time.time())
        sayfa.reload(wait_until="domcontentloaded", timeout=30000)
        print("[bekci] n11 canli tutma: sayfa yenilendi", flush=True)
        _SON_EYLEM["n11"] = (time.time(), "canlı tutma (sayfa yenileme)")
        olay_yaz("n11", "yenileme", cerez_bitis=_saat((_NABIZ.get("n11") or {}).get("bitis")))
    except Exception as e:
        _sessiz(e)


def _id_canli_tut(sayfa) -> None:

    try:
        _varlik_goster("id", sayfa)
        saat = time.localtime().tm_hour
        if not (8 <= saat < 22):
            return
        m = durum_oku().get("id") or {}
        if time.time() - float(m.get("sonCanliTutma") or 0) < 6 * 3600:
            return
        durum_yaz("id", sonCanliTutma=time.time())
        sayfa.reload(wait_until="domcontentloaded", timeout=30000)
        print("[bekci] id canli tutma: sayfa yenilendi", flush=True)
        _SON_EYLEM["id"] = (time.time(), "canlı tutma (sayfa yenileme)")
        olay_yaz("id", "yenileme", cerez_bitis=_saat((_NABIZ.get("id") or {}).get("bitis")))
    except Exception as e:
        _sessiz(e)


def _paz_canli_tut(sayfa) -> None:

    try:
        _varlik_goster("paz", sayfa)
        saat = time.localtime().tm_hour
        if not (8 <= saat < 22):
            return
        m = durum_oku().get("paz") or {}
        if time.time() - float(m.get("sonCanliTutma") or 0) < 6 * 3600:
            return
        durum_yaz("paz", sonCanliTutma=time.time())
        sayfa.reload(wait_until="domcontentloaded", timeout=30000)
        print("[bekci] paz canli tutma: sayfa yenilendi", flush=True)
        _SON_EYLEM["paz"] = (time.time(), "canlı tutma (sayfa yenileme)")
        olay_yaz("paz", "yenileme", cerez_bitis=_saat((_NABIZ.get("paz") or {}).get("bitis")))
    except Exception as e:
        _sessiz(e)


def hb_oturum_sagla(zorla: bool = False) -> str:

    if not cdp_sagla():
        _altyapi_yaz("hb", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["hb"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sayfa = next((x for x in ctx.pages if _domain(x.url, bilgi["url"])), None)
            if not zorla and sayfa is not None and _oturum_var_mi("hb", sayfa):
                durum_yaz("hb", durum="acik", ardisikHata=0, mesaj="")
                _hb_canli_tut(sayfa)
                br.close()
                return "zaten_acik"
            izin, neden = hb_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("hb", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("hb")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("hb", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("hb")
            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(5)
            except Exception as _sh:
                _sessiz(_sh)
            if _oturum_var_mi("hb", sayfa) and not (zorla and _giris_sayfasinda("hb", sayfa, _GIRIS_YON_BEKLE_SN)):
                durum_yaz("hb", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("hb")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("hb", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("hb")
            sonuc = _izli_giris("hb", _hb_giris, sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("hb", sonuc, _HB_MESAJ)
    if sonuc == "giris_yapildi":
        _flag = ROOT / "data" / "hb_pause.flag"
        if _flag.exists():
            _flag.unlink(missing_ok=True)
            print("[bekci] hb oturum açıldı — hb_pause.flag kaldırıldı", flush=True)
    print(f"[bekci] hb otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("hb", sonuc)
    return sonuc


def _kucuk(s) -> str:

    return str(s or "").replace("İ", "i").lower()


_SMS_RAF: list = []
_SMS_RAF_KILIT = _threading.Lock()
_SMS_RAF_OMUR_SN = 240
_SMS_RAF_AZAMI = 20


def _sms_rafa_birak(veri: dict) -> None:
    try:
        with _SMS_RAF_KILIT:
            _SMS_RAF.append(dict(veri, _raf=time.time()))
            del _SMS_RAF[:-_SMS_RAF_AZAMI]
    except Exception as e:
        _sessiz(e)


def _sms_raftan_al(ipuclari) -> dict | None:

    if not ipuclari:
        return None
    simdi = time.time()
    with _SMS_RAF_KILIT:
        _SMS_RAF[:] = [s for s in _SMS_RAF if simdi - float(s.get("_raf") or 0) <= _SMS_RAF_OMUR_SN]
        for i, s in enumerate(_SMS_RAF):
            if any(ip in _kucuk(s.get("text")) or ip in _kucuk(s.get("sender")) for ip in ipuclari):
                return _SMS_RAF.pop(i)
    return None


def _sms_otp_bekle(ipucu="", bekle_sn: int = 170,
                   en_erken: float | None = None, sart=(), vazgec=None) -> str | None:

    import re
    try:
        anahtar = (ROOT / "data" / "kokpit_erisim_anahtari.txt").read_text(
            encoding="utf-8").strip()
    except Exception:
        _iz("SMS köprüsü anahtarı okunamadı (data/kokpit_erisim_anahtari.txt)")
        return None
    ipuclari = [_kucuk(i) for i in (ipucu if isinstance(ipucu, (list, tuple, set)) else [ipucu]) if i]
    sartlar = [_kucuk(i) for i in (sart if isinstance(sart, (list, tuple, set)) else [sart]) if i]
    port = os.environ.get("KOKPIT_PORT", "8901")
    baslangic = time.time()
    gelen = 0
    _IZ_YEREL.sms_kodsuz = False
    _iz("SMS bekleniyor", ipucu="/".join(ipuclari), en_fazla_sn=int(bekle_sn))
    while time.time() - baslangic < bekle_sn:
        if vazgec is not None:
            try:
                if vazgec():
                    _iz("SMS beklemesi bırakıldı — oturum bu arada açıldı (kod elle girilmiş)")
                    return None
            except Exception as _sh:
                _sessiz(_sh)
        veri = _sms_raftan_al(ipuclari)
        if veri is None:

            kalan = max(1.0, min(10.0, bekle_sn - (time.time() - baslangic)))
            try:
                istek = urllib.request.Request(
                    f"http://127.0.0.1:{port}/sms/wait?timeout={int(kalan)}",
                    headers={"X-Kokpit-Anahtar": anahtar})
                with urllib.request.urlopen(istek, timeout=kalan + 40) as r:
                    veri = json.loads(r.read().decode("utf-8"))
            except Exception:
                time.sleep(2)
                continue
            if veri.get("timeout"):
                continue
        metin = str(veri.get("text") or "")
        kimden = str(veri.get("sender") or "")
        gelen += 1

        maskeli = re.sub(r"[0-9]{4,8}", "######", " ".join(metin.split())[:90])
        print(f"[bekci] SMS köprüye düştü: {kimden[:20]} → {maskeli}", flush=True)
        gecen = round(time.time() - baslangic, 1)


        if ipuclari and not any(i in _kucuk(metin) or i in _kucuk(kimden) for i in ipuclari):
            _iz("SMS geldi ama bu pazaryerinin DEĞİL — atlandı", gonderen=kimden,
                beklenen="/".join(ipuclari), metin=maskeli[:60])
            _sms_rafa_birak(veri)
            continue


        try:
            if en_erken and float(veri.get("ts") or 0) and float(veri["ts"]) < en_erken - 2:
                print("[bekci] SMS bayat (kod istenmeden önce gelmiş) — atlandı", flush=True)
                _iz("SMS geldi ama BAYAT (kod istenmeden önce gelmiş) — atlandı", gonderen=kimden)
                continue
        except (TypeError, ValueError) as _sh:
            _sessiz(_sh)
        if sartlar and not any(i in _kucuk(metin) for i in sartlar):
            _iz("SMS bu pazaryerinden ama DOĞRULAMA KODU SMS'i değil — atlandı", gonderen=kimden, metin=maskeli[:60])
            continue

        m = re.search(r"(?:kodunuz|şifreniz|sifreniz)[:\s]+(\d{4,6})\b", metin.lower()) \
            or re.search(r"\b(\d{4,6})\b", metin)
        if m:
            _iz("SMS kodu alındı", gonderen=kimden, hane=len(m.group(1)), bekleme_sn=gecen,
                yol=str(veri.get("kaynak") or ""))
            return m.group(1)
        _IZ_YEREL.sms_kodsuz = True
        _iz("SMS geldi ama içinde KOD bulunamadı", gonderen=kimden, metin=maskeli[:60])
    _iz("SMS beklenen sürede GELMEDİ", bekleme_sn=int(bekle_sn), gelen_sms=gelen)
    return None

def _id_oturum_var_mi(sayfa) -> bool:

    try:
        if "satici.idefix.com" not in (sayfa.url or ""):
            return False
        tok = sayfa.evaluate(MARKETLER["id"]["token_js"]) or ""
        if not str(tok).strip():
            return False
    except Exception:
        return False


    try:
        return sayfa.evaluate(MARKETLER["id"]["dogrula_js"]) != "kapali"
    except Exception as _sh:
        _sessiz(_sh)
        return True


def _id_giris(sayfa, kim: dict, uyku=time.sleep) -> str:

    bilgi = MARKETLER["id"]

    def _kutu(seciler, bekle_sn=2):
        for _ in range(int(bekle_sn * 2)):
            for sec in seciler:
                try:
                    aday = sayfa.query_selector(sec)
                    if aday and aday.is_visible():
                        return aday
                except Exception as _sh:
                    _sessiz(_sh)
            uyku(0.5)
        return None

    def _gonder(kutu):
        for metin in bilgi["buton_metin"]:
            try:
                btn = sayfa.query_selector(f'button:has-text("{metin}")')
                if btn and btn.is_visible():
                    btn.click()
                    return
            except Exception as _sh:
                _sessiz(_sh)
        kutu.press("Enter")

    try:
        if "/auth/login" not in (sayfa.url or ""):
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(3)
        email = _kutu(bilgi["email_aday"], bekle_sn=4)
        if not email:
            return "form_yok"
        _iz("giriş formu bulundu", sayfa)
        _insan_gibi_yaz(lambda: _kutu(bilgi["email_aday"], bekle_sn=1), kim["email"], uyku)
        uyku(0.8)
        sifre = _kutu(bilgi["sifre_aday"], bekle_sn=4)
        if not sifre:
            return "form_yok"
        _insan_gibi_yaz(lambda: _kutu(bilgi["sifre_aday"], bekle_sn=1), kim["sifre"], uyku)
        uyku(0.8)
        sms_istek_ani = time.time()
        _gonder(sifre)
        _iz("e-posta + şifre yazıldı, 'Devam et' düğmesine basıldı")

        durum_yaz("id", durum="gonderildi")
        for _ in range(25):
            uyku(1)
            if _id_oturum_var_mi(sayfa):
                return "giris_yapildi"
            otp = None
            for el in sayfa.query_selector_all("input"):
                try:
                    if not el.is_visible():
                        continue
                    tip = (el.get_attribute("type") or "text").lower()
                    ad = (el.get_attribute("name") or "").lower()
                    if tip in ("email", "password") or ad in ("email", "password"):
                        continue
                    otp = el
                    break
                except Exception as _sh:
                    _sessiz(_sh)
            if otp is not None:
                break
            try:
                metin = (sayfa.inner_text("body") or "").lower()
            except Exception:
                metin = ""
            if any(k in metin for k in ("hatalı", "yanlış", "geçersiz")):
                return "sifre_hatali"
        if otp is None:
            return "form_yok"
        durum_yaz("id", durum="kod_bekleniyor",
                  mesaj="SMS bekleniyor (köprüden otomatik okunacak)")
        _iz("kod kutusu açıldı", sayfa)
        kod = _sms_otp_bekle(ipucu=bilgi["sms_numara_ipucu"], bekle_sn=150, en_erken=sms_istek_ani)
        if not kod:
            return "otp_gelmedi"
        _insan_gibi_yaz(lambda: otp if otp.is_visible() else None, kod, uyku)
        uyku(0.8)
        try:
            _gonder(otp)
            _iz("kod yazıldı, onay düğmesine basıldı")
        except Exception as e:
            _iz("kod yazıldı; onay basılamadı (sayfa değişmiş olabilir): " + _maske(str(e).split("Call log")[0], 90))
        for _tur in range(30):
            uyku(1)
            if _id_oturum_var_mi(sayfa):
                return "giris_yapildi"
            if _tur in (1, 4, 10, 22):
                _iz(f"oturum bekleniyor ({_tur + 1}. sn)", sayfa)
        return "oturum_kurulamadi"
    except Exception as e:
        return f"hata:{str(e)[:150]}"


def id_oturum_sagla(zorla: bool = False) -> str:

    if not cdp_sagla():
        _altyapi_yaz("id", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["id"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sayfa = next((x for x in ctx.pages if _domain(x.url, bilgi["url"])), None)
            if not zorla and sayfa is not None and _id_oturum_var_mi(sayfa):
                durum_yaz("id", durum="acik", ardisikHata=0, mesaj="")
                _id_canli_tut(sayfa)
                br.close()
                return "zaten_acik"
            izin, neden = id_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("id", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("id")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("id", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("id")
            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
            except Exception as _sh:
                _sessiz(_sh)
            if _id_oturum_var_mi(sayfa) and not (zorla and _giris_sayfasinda("id", sayfa, _GIRIS_YON_BEKLE_SN)):
                durum_yaz("id", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("id")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("id", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("id")
            sonuc = _izli_giris("id", _id_giris, sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("id", sonuc, _ID_MESAJ)
    print(f"[bekci] id otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("id", sonuc)
    return sonuc


def _n11_oturum_var_mi(sayfa) -> bool:

    try:
        if "so.n11.com" not in str(sayfa.url or ""):
            return False

        cerez_var = any(c.get("name") == MARKETLER["n11"]["cookie"] for c in sayfa.context.cookies("https://so.n11.com"))
        u = str(sayfa.url or "")
        if "so.n11.com" not in u or "/selleroffice/login" in u:
            return False
        return cerez_var
    except Exception:
        return False


def _n11_giris(sayfa, kim: dict, uyku=time.sleep) -> str:

    bilgi = MARKETLER["n11"]

    def _kutu(seciler, bekle_sn=2):
        for _ in range(int(bekle_sn * 2)):
            for sec in seciler:
                try:
                    aday = sayfa.query_selector(sec)
                    if aday and aday.is_visible():
                        return aday
                except Exception as _sh:
                    _sessiz(_sh)
            uyku(0.5)
        return None

    def _gonder(kutu):
        for metin in bilgi["buton_metin"]:
            try:
                btn = sayfa.query_selector(f'button:has-text("{metin}")')
                if btn and btn.is_visible():
                    btn.click()
                    return
            except Exception as _sh:
                _sessiz(_sh)
        kutu.press("Enter")

    def _temiz_yaz(seciller, metin):
        kutu = _kutu(seciller, bekle_sn=4)
        if not kutu:
            return None
        kutu.click()
        kutu.press("Control+A")
        kutu.press("Backspace")
        uyku(0.3)
        for ch in str(metin):
            kutu.type(ch, delay=80)
        uyku(0.5)
        return _kutu(bilgi["email_aday"], bekle_sn=1)

    try:
        if "/selleroffice/login" not in (sayfa.url or ""):
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(10)

            for _ in range(20):
                uyku(0.5)
                uname = sayfa.query_selector('input#login-username')
                pwd = sayfa.query_selector('input#login-password')
                if uname and pwd:
                    break


        if _n11_oturum_var_mi(sayfa):
            _iz("giriş sayfası yerine panel açıldı — oturum zaten açık", sayfa)
            return "giris_yapildi"
        _iz("giriş sayfası", sayfa)


        user = _temiz_yaz(bilgi["email_aday"], kim["email"])
        if not user:
            print("[bekci] N11: email input not found, trying fallback", flush=True)

            any_input = _kutu(['input[type=text]', 'input:not([type=password]):not([type=hidden])'], bekle_sn=5)
            if any_input:
                any_input.click()
                any_input.press("Control+A")
                any_input.press("Backspace")
                for ch in str(kim["email"]):
                    any_input.type(ch, delay=80)
                uyku(0.8)
                user = any_input
            if not user:
                print("[bekci] N11: form_yok - email input not found", flush=True)
                return "form_yok"
        uyku(1.0)

        sifre = _kutu(bilgi["sifre_aday"], bekle_sn=5)
        if not sifre:
            return "form_yok"
        sifre.click()
        sifre.press("Control+A")
        sifre.press("Backspace")
        uyku(0.3)
        for ch in str(kim["sifre"]):
            sifre.type(ch, delay=80)
        uyku(0.8)

        sms_istek_ani = time.time()
        _gonder(sifre)
        _iz("kullanıcı adı + şifre yazıldı, 'Giriş Yap' düğmesine basıldı")


        durum_yaz("n11", durum="gonderildi")
        otp_kutus = []
        for _ in range(30):
            uyku(1)
            if _n11_oturum_var_mi(sayfa):
                return "giris_yapildi"

            if (_gorunur(sayfa, 'iframe[src*="recaptcha/api2/bframe"]')
                    or _gorunur(sayfa, 'iframe[title*="reCAPTCHA" i][src*="bframe"]')):
                return "captcha"
            try:
                _metin = (sayfa.inner_text("body") or "").lower()
            except Exception:
                _metin = ""
            if any(k in _metin for k in ("şifre hatalı", "hatalı şifre", "şifreniz hatalı", "kullanıcı adı veya şifre",
                                         "e-posta veya şifre", "kullanıcı adınız veya şifreniz")):
                return "sifre_hatali"
            try:
                otp_kutus = []
                for sec in bilgi["otp_aday"]:
                    adaylar = sayfa.query_selector_all(sec)
                    for el in adaylar:
                        if el.is_visible():
                            otp_kutus.append(el)
                if len(otp_kutus) >= 6:
                    break
            except Exception as _sh:
                _sessiz(_sh)
        if len(otp_kutus) < 6:

            return "oturum_kurulamadi"

        durum_yaz("n11", durum="kod_bekleniyor", mesaj="SMS bekleniyor (köprüden otomatik okunacak)")
        _iz("kod kutuları açıldı", sayfa)
        kod = _sms_otp_bekle(ipucu=bilgi["sms_numara_ipucu"], bekle_sn=_N11_OTP_BEKLE_SN, en_erken=sms_istek_ani)
        if not kod:


            return "sms_kodsuz" if getattr(_IZ_YEREL, "sms_kodsuz", False) else "otp_gelmedi"


        kod_str = str(kod).zfill(6)
        for i, ch in enumerate(kod_str):
            if i < len(otp_kutus):
                otp_kutus[i].click()
                otp_kutus[i].type(ch, delay=80)
        uyku(0.8)


        dogrula = None
        for _ in range(10):
            try:
                dogrula = sayfa.query_selector('button:has-text("Doğrula")')
                if dogrula and dogrula.is_visible() and dogrula.is_enabled():
                    break
            except Exception as _sh:
                _sessiz(_sh)
            dogrula = None
            uyku(0.5)
        if dogrula is not None:
            dogrula.click()
        else:
            otp_kutus[-1].press("Enter")
        _iz("kod yazıldı, 'Doğrula' " + ("düğmesine basıldı" if dogrula is not None
                                         else "düğmesi etkinleşmedi — Enter'a basıldı"), sayfa)

        for _ in range(30):
            uyku(1)
            if _n11_oturum_var_mi(sayfa):
                return "giris_yapildi"
        return "oturum_kurulamadi"

    except Exception as e:
        return f"hata:{str(e)[:150]}"


def n11_oturum_sagla(zorla: bool = False) -> str:

    if not cdp_sagla():
        _altyapi_yaz("n11", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["n11"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sayfa = next((x for x in ctx.pages if _domain(x.url, bilgi["url"])), None)
            if not zorla and sayfa is not None and _n11_oturum_var_mi(sayfa):
                durum_yaz("n11", durum="acik", ardisikHata=0, mesaj="")
                _n11_canli_tut(sayfa)
                br.close()
                return "zaten_acik"
            izin, neden = n11_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("n11", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("n11")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("n11", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("n11")
            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
            except Exception as _sh:
                _sessiz(_sh)
            if _n11_oturum_var_mi(sayfa) and not _giris_sayfasinda("n11", sayfa, _GIRIS_YON_BEKLE_SN):
                durum_yaz("n11", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("n11")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("n11", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("n11")
            sonuc = _izli_giris("n11", _n11_giris, sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("n11", sonuc, _N11_MESAJ)
    print(f"[bekci] n11 otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("n11", sonuc)
    return sonuc


_PAZ_HOSTLAR = ("https://isortagim.pazarama.com", "https://isortagimgiris.pazarama.com")
_PAZ_OTURUM_CEREZ = {".AspNetCore.Cookies", ".AspNetCore.Identity.Application", "idsrv.session"}
_PAZ_OTP_KUTU = "#otp-modal #otp-input input:not(#otp-value)"
_PAZ_OIDC_JS = """() => { try { for (const s of [sessionStorage, localStorage])
  for (let i = 0; i < s.length; i++) if (String(s.key(i)).indexOf('oidc.user:') === 0) return true;
} catch (e) {} return false; }"""

_PAZ_TELEFON_JS = """(ipucu) => {
  const kutu = document.querySelector('#divPhoneList');
  if (!kutu) return 'liste yok';
  const r = [...kutu.querySelectorAll('input[type=radio][name="SelectedPhone"]')];
  if (!r.length) return 'liste boş';
  const et = e => ((e.labels && e.labels[0] ? e.labels[0].innerText : '') || '').replace(/\\s+/g, '');
  const hedef = r.filter(e => et(e).endsWith(ipucu));
  if (hedef.length !== 1) return 'sonu ' + ipucu + ' olan numara yok (' + r.map(e => et(e).slice(-4)).join(', ') + ')';
  return hedef[0].id;
}"""
_PAZ_HATA_JS = """() => { const g = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  for (const e of document.querySelectorAll('#ErrorMessage,.validation-summary-errors,.text-danger,[class*=error],[id*=Error]')) {
    const t = (e.innerText || '').trim().replace(/\\s+/g, ' ');
    if (t && g(e)) return t.slice(0, 110);
  } return ''; }"""


def _paz_panelde_mi(sayfa) -> bool:

    try:
        from urllib.parse import urlparse
        u = urlparse(sayfa.url or "")
        return (u.hostname == "isortagim.pazarama.com"
                and not u.path.lower().startswith(("/callback", "/account/login")))
    except Exception as _sh:
        _sessiz(_sh)
        return False


def _paz_oturum_var_mi(sayfa) -> bool:

    try:
        if "pazarama.com" not in (sayfa.url or ""):
            return False
        if any(c.get("name") in _PAZ_OTURUM_CEREZ for c in sayfa.context.cookies(list(_PAZ_HOSTLAR))):
            return True
        return _paz_panelde_mi(sayfa) and bool(sayfa.evaluate(_PAZ_OIDC_JS))
    except Exception:
        return False


def _paz_sayfa_hatasi(sayfa) -> str:

    try:
        return str(sayfa.evaluate(_PAZ_HATA_JS) or "")
    except Exception as _sh:
        _sessiz(_sh)
        return ""


def _paz_telefon_sec(sayfa, ipucu: str, uyku=time.sleep, bas_izi=None) -> str:

    def _gorunur(sec):
        try:
            el = sayfa.query_selector(sec)
            return bool(el and el.is_visible())
        except Exception as _sh:
            _sessiz(_sh)
            return False

    for _ in range(50):
        if _gorunur(_PAZ_OTP_KUTU):
            return "otp_acik"
        if _gorunur("#details-modal #submit-button-phone"):
            break
        if _giris_basarili("paz", sayfa, bas_izi):
            return "giris_yapildi"
        uyku(0.5)
    else:
        try:
            if sayfa.evaluate("() => { const e = document.querySelector('[name=\"cf-turnstile-response\"]');"
                              " return !!e && !e.value; }"):
                return "captcha"
        except Exception as _sh:
            _sessiz(_sh)
        hata = _paz_sayfa_hatasi(sayfa)
        if "hatalı" in hata.lower() or "yanlış" in hata.lower():
            return "sifre_hatali:" + hata
        return "telefon_yok:" + (hata or "telefon seçim penceresi açılmadı")
    _iz("telefon seçim penceresi açıldı", sayfa)
    uyku(0.8)
    try:
        rid = str(sayfa.evaluate(_PAZ_TELEFON_JS, str(ipucu)) or "")
    except Exception as e:
        _sessiz(e)
        rid = "liste okunamadı"
    if not rid.startswith("SelectedPhone"):
        return "telefon_yok:" + rid
    try:
        sayfa.click(f'#divPhoneList label[for="{rid}"]', timeout=8000)
        uyku(0.6)
        if not sayfa.evaluate("id => !!(document.getElementById(id) || {}).checked", rid):
            return "telefon_yok:numara işaretlenemedi"
        sayfa.click("#details-modal #submit-button-phone", timeout=8000)
    except Exception as e:
        _sessiz(e)
        return "sms_istenemedi:" + str(e)[:80]
    _iz("numara seçildi, kod (SMS) istendi")
    for _ in range(40):
        uyku(0.5)
        if _gorunur(_PAZ_OTP_KUTU):
            return "otp_acik"
    return "sms_istenemedi:" + (_paz_sayfa_hatasi(sayfa) or "kod penceresi açılmadı")


def _paz_panele_otur(sayfa, bilgi: dict, uyku=time.sleep) -> None:

    try:
        for _ in range(30):
            if _paz_panelde_mi(sayfa):
                break
            uyku(0.5)
        else:
            sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
            uyku(4)
        atla = ("_ga", "_fbp", "__cf", "_cf", "__dn", "_dd")
        cerez = sorted({f'{c.get("name")}@{c.get("domain")}' for c in sayfa.context.cookies(list(_PAZ_HOSTLAR))
                        if not str(c.get("name") or "").startswith(atla)})
        depo = sayfa.evaluate("() => { const a = []; for (const s of [sessionStorage, localStorage])"
                              " for (let i = 0; i < s.length; i++) a.push(String(s.key(i)).slice(0, 40));"
                              " return a; }") or []
        print(f"[bekci] paz oturum izi: url={str(sayfa.url)[:60]} cerez={cerez} depo={list(depo)[:12]}",
              flush=True)
    except Exception as _sh:
        _sessiz(_sh)


def _paz_giris(sayfa, kim: dict, uyku=time.sleep) -> str:

    bilgi = MARKETLER["paz"]
    bas_izi = _cerez_izi("paz", sayfa)

    def _kutu(seciler, bekle_sn=2):
        for _ in range(int(bekle_sn * 2)):
            for sec in seciler:
                try:
                    aday = sayfa.query_selector(sec)
                    if aday and aday.is_visible():
                        return aday
                except Exception as _sh:
                    _sessiz(_sh)
            uyku(0.5)
        return None

    def _gonder(kutu):
        for metin in bilgi["buton_metin"]:
            try:

                selectors = [
                    f'button:has-text("{metin}")',
                    f'button:has-text("{metin.strip()}")',
                    f'button[id="submit-button"]',
                    f'button[type="submit"]',
                ]
                btn = None
                for sel in selectors:
                    btn = sayfa.query_selector(sel)
                    if btn and btn.is_visible():
                        break
                if btn and btn.is_visible():

                    for _ in range(40):
                        if btn.is_enabled():
                            break
                        uyku(0.5)
                    if btn.is_enabled():

                        try:
                            btn.click(no_wait_after=True)
                        except Exception:
                            try:
                                btn.click(force=True)
                            except Exception:
                                sayfa.evaluate("btn => btn.click()", btn)
                        return
            except Exception as _sh:
                _sessiz(_sh)
        kutu.press("Enter")

    def _temiz_yaz(seciller, metin):
        kutu = _kutu(seciller, bekle_sn=4)
        if not kutu:
            return None
        kutu.click()
        kutu.press("Control+A")
        kutu.press("Backspace")
        uyku(0.3)
        for ch in str(metin):
            kutu.type(ch, delay=80)
        uyku(0.5)
        return _kutu(seciller, bekle_sn=1)

    try:


        for _ in range(30):
            if "/Account/Login" in (sayfa.url or ""):
                break
            uyku(0.5)
        if "/Account/Login" not in (sayfa.url or ""):
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(8)

            for _ in range(20):
                uyku(0.5)
                if sayfa.query_selector('input#Username') and sayfa.query_selector('input#Password'):
                    break

        _iz("giriş sayfası açık", sayfa)

        user = _temiz_yaz(bilgi["email_aday"], kim["email"])
        if not user:
            return "form_yok"
        uyku(1.0)

        sifre = _kutu(bilgi["sifre_aday"], bekle_sn=5)
        if not sifre:
            return "form_yok"
        sifre.click()
        sifre.press("Control+A")
        sifre.press("Backspace")
        uyku(0.3)
        for ch in str(kim["sifre"]):
            sifre.type(ch, delay=80)
        uyku(0.8)


        for _ in range(20):
            btn = sayfa.query_selector('button#submit-button')
            if btn and btn.is_visible() and btn.is_enabled():
                break
            uyku(0.5)

        _gonder(sifre)
        _iz("e-posta + şifre yazıldı, 'Giriş' düğmesine basıldı")


        durum_yaz("paz", durum="gonderildi")
        sms_istek_ani = time.time()
        adim = _paz_telefon_sec(sayfa, bilgi["telefon_ipucu"], uyku, bas_izi)
        _iz("telefon adımı sonucu: " + str(adim).split(":")[0], sayfa)
        if adim != "otp_acik":
            return adim


        durum_yaz("paz", durum="kod_bekleniyor", mesaj="SMS bekleniyor (köprüden otomatik okunacak)")
        otp_kutus = []
        for _ in range(10):
            try:
                otp_kutus = [el for sec in bilgi["otp_aday"]
                             for el in sayfa.query_selector_all(sec) if el.is_visible()]
            except Exception as _sh:
                _sessiz(_sh)
                otp_kutus = []
            if len(otp_kutus) >= 6:
                break
            uyku(0.5)
        if len(otp_kutus) < 6:
            return "otp_formu_yok"

        _iz("kod penceresi açık, 6 kutu görünüyor", sayfa)
        kod = _sms_otp_bekle(ipucu=bilgi["sms_numara_ipucu"], bekle_sn=_PAZ_OTP_BEKLE_SN,
                             en_erken=sms_istek_ani)
        if not kod:
            return "otp_gelmedi"


        kod_str = str(kod).zfill(6)
        for i, ch in enumerate(kod_str):
            if i < len(otp_kutus):
                otp_kutus[i].click()
                otp_kutus[i].type(ch, delay=80)
        uyku(0.8)
        _iz("kod 6 kutuya yazıldı", sayfa)


        try:
            sayfa.click("#otp-modal #submit-button-otp", timeout=8000)
        except Exception as _sh:
            _sessiz(_sh)
            return "oturum_kurulamadi:kod onay düğmesine basılamadı (süre dolmuş olabilir)"

        _iz("kod onay düğmesine basıldı")
        panelde = 0
        for _tur in range(40):
            uyku(1)
            panelde = panelde + 1 if _paz_panelde_mi(sayfa) else 0
            if _giris_basarili("paz", sayfa, bas_izi) or panelde >= 6:
                _paz_panele_otur(sayfa, bilgi, uyku)
                return "giris_yapildi"
            if _tur in (0, 1, 2, 4, 8, 15, 30):
                _iz(f"oturum bekleniyor ({_tur + 1}. sn)", sayfa)
        return "oturum_kurulamadi:" + _paz_sayfa_hatasi(sayfa)

    except Exception as e:
        return f"hata:{str(e)[:150]}"


def _paz_sekme(ctx, bilgi: dict):

    panel = [x for x in ctx.pages if _domain(x.url, bilgi["url"])]
    giris = [x for x in ctx.pages if _domain(x.url, _PAZ_HOSTLAR[1])]
    sec = (panel or giris or [None])[0]
    for x in giris:
        if x is not sec:
            try:
                x.close()
            except Exception as _sh:
                _sessiz(_sh)
    return sec


def paz_oturum_sagla(zorla: bool = False) -> str:

    if not cdp_sagla():
        _altyapi_yaz("paz", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["paz"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sayfa = _paz_sekme(ctx, bilgi)
            if not zorla and sayfa is not None and _paz_oturum_var_mi(sayfa):
                durum_yaz("paz", durum="acik", ardisikHata=0, mesaj="")
                _paz_canli_tut(sayfa)
                br.close()
                return "zaten_acik"
            izin, neden = paz_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("paz", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("paz")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("paz", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("paz")
            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
            except Exception as _sh:
                _sessiz(_sh)
            if _paz_oturum_var_mi(sayfa) and not (zorla and _giris_sayfasinda("paz", sayfa, _GIRIS_YON_BEKLE_SN)):
                durum_yaz("paz", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("paz")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("paz", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("paz")
            sonuc = _izli_giris("paz", _paz_giris, sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("paz", sonuc, _PAZ_MESAJ)
    print(f"[bekci] paz otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("paz", sonuc)
    return sonuc


PTT_KURAL = dict(OTO_KURAL)
_PTT_HATA_METIN = ("şifre hatalı", "hatalı şifre", "şifreniz hatalı", "e-posta veya şifre", "eposta veya şifre",
                   "kullanıcı adı veya şifre", "bilgileriniz hatalı", "hatalı giriş", "kullanıcı bulunamadı",
                   "geçersiz e-posta", "bilgilerinizi kontrol")
_PTT_KOD_KUTU_JS = """() => { const g = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none'; };
  return [...document.querySelectorAll('input')].filter(g).filter(e =>
    !['email', 'password', 'hidden', 'checkbox', 'radio', 'submit', 'button', 'search'].includes((e.type || 'text').toLowerCase())
    && (e.name || '').toLowerCase() !== 'email').length; }"""


_PTT_OTP_BEKLE_SN = 170
_PTT_KOD_SONUC_BEKLE_SN = 25

_PTT_KOD_SECICI = ("input:not([type=email]):not([type=password]):not([type=hidden]):not([type=checkbox])"
                   ":not([type=radio]):not([type=submit]):not([type=button]):not([type=search]):not([name=email])")


def ptt_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("ptt", PTT_KURAL, zorla, simdi)


def _ptt_oturum_var_mi(sayfa) -> bool:

    try:
        from urllib.parse import urlparse
        if urlparse(str(sayfa.url or "")).hostname != "merchant.pttavm.com":
            return False
        sifre_gorunur = False
        try:
            kutu = sayfa.query_selector("input[type=password]")
            sifre_gorunur = bool(kutu and kutu.is_visible())
        except Exception as _sh:
            _sessiz(_sh)
        u = urlparse(str(sayfa.url or ""))
        return u.hostname == "merchant.pttavm.com" and "/magaza-giris" not in (u.path or "") and not sifre_gorunur
    except Exception:
        return False


def _ptt_token_canli(sayfa) -> bool | None:

    try:
        from src import ptt_sorular as _ps
        ham = sayfa.evaluate(_ps.yokla_ifadesi())
        sonuc = _ps.yoklama_sonucu(ham)
        try:
            tani = str((json.loads(ham) if isinstance(ham, str) else ham or [{}])[0].get("t") or "")
        except Exception:
            tani = ""
        if sonuc is True and "yenileme=ok" in tani:
            olay_yaz("ptt", "token_yenilendi", mesaj="erişim token'ı panelin yenileme zinciriyle tazelendi")
        if sonuc is False:
            olay_yaz("ptt", "token_olu", mesaj=("yenileme 401 — oturum sunucuda bitmiş · " + tani)[:200])
        return sonuc
    except Exception as e:
        _sessiz(e)
        return None


_PTT_BAYAT_CEREZ_SIL_JS = """() => { for (const ad of ['accessToken', 'refreshToken', 'loggedIn']) {
    document.cookie = ad + '=; domain=.pttavm.com; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT';
    document.cookie = ad + '=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT'; } return 1; }"""


def _ptt_bayat_oturumu_temizle(sayfa) -> None:

    try:
        sayfa.evaluate(_PTT_BAYAT_CEREZ_SIL_JS)
        olay_yaz("ptt", "bayat_cerez_silindi", mesaj="ölü oturumun çerezleri silindi — giriş formu açılacak")
    except Exception as e:
        _sessiz(e)


def _ptt_giris(sayfa, kim: dict, uyku=time.sleep) -> str:

    bilgi = MARKETLER["ptt"]
    try:
        if "/magaza-giris" not in (sayfa.url or ""):
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(3)
        if _ptt_oturum_var_mi(sayfa):
            if _ptt_token_canli(sayfa) is not False:
                _iz("giriş sayfası yerine panel açıldı — oturum zaten açık", sayfa)
                return "giris_yapildi"

            _iz("panel açıldı ama oturum ölü (token yenilenemedi) — bayat çerezler silinip giriş formuna dönülüyor", sayfa)
            _ptt_bayat_oturumu_temizle(sayfa)
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(3)
        email = next((s for s in bilgi["email_aday"] if _gorunur(sayfa, s)), None)
        sifre = next((s for s in bilgi["sifre_aday"] if _gorunur(sayfa, s)), None)
        if not email or not sifre:
            return "form_yok"
        _iz("giriş formu bulundu", sayfa)
        sayfa.fill(email, str(kim["email"]))
        uyku(0.4)
        sayfa.fill(sifre, str(kim["sifre"]))
        uyku(0.4)
        sms_istek_ani = time.time()
        kod_denendi = False
        tiklandi = False
        for metin in bilgi["buton_metin"]:
            for sec in (f'button[type=submit]:has-text("{metin}")', f'form button:has-text("{metin}")'):
                try:
                    dugme = sayfa.query_selector(sec)
                    if dugme and dugme.is_visible() and dugme.is_enabled():
                        dugme.click()
                        tiklandi = True
                        break
                except Exception as _sh:
                    _sessiz(_sh)
            if tiklandi:
                break
        if not tiklandi:
            sayfa.press(sifre, "Enter")
        durum_yaz("ptt", durum="gonderildi")
        _iz("e-posta + şifre yazıldı, " + ("'Giriş Yap' düğmesine basıldı" if tiklandi else "düğme bulunamadı — Enter'a basıldı"))
        for _tur in range(40):
            uyku(1)
            if _ptt_oturum_var_mi(sayfa):
                return "giris_yapildi"
            if (_gorunur(sayfa, 'iframe[src*="recaptcha/api2/bframe"]')
                    or _gorunur(sayfa, 'iframe[title*="reCAPTCHA" i][src*="bframe"]')):
                return "captcha"
            try:
                metin = (sayfa.inner_text("body") or "").lower()
            except Exception:
                metin = ""
            if any(k in metin for k in _PTT_HATA_METIN):
                return "sifre_hatali"
            if _tur >= 2:
                kod_ekrani = False
                try:
                    kod_ekrani = int(sayfa.evaluate(_PTT_KOD_KUTU_JS) or 0) > 0
                except Exception as _sh:
                    _sessiz(_sh)
                if kod_ekrani:
                    if kod_denendi:


                        for _b in range(_PTT_KOD_SONUC_BEKLE_SN):
                            uyku(1)
                            if _ptt_oturum_var_mi(sayfa):
                                return "giris_yapildi"
                        _iz("kod yazıldı ama PTT oturumu açmadı (kod kabul edilmedi ya da ekran değişmedi)", sayfa)
                        return "kod_istendi"
                    kod_denendi = True
                    durum_yaz("ptt", durum="kod_bekleniyor", mesaj="SMS kodu bekleniyor (köprüden otomatik okunacak)")
                    _iz("PTT kod / doğrulama istiyor", sayfa)
                    kod = _sms_otp_bekle(ipucu=bilgi["sms_numara_ipucu"], bekle_sn=_PTT_OTP_BEKLE_SN,
                                         en_erken=sms_istek_ani, sart=bilgi.get("sms_metin_sart") or (),
                                         vazgec=lambda: _ptt_oturum_var_mi(sayfa))
                    if not kod:
                        if _ptt_oturum_var_mi(sayfa):
                            return "giris_yapildi"
                        return "sms_kodsuz" if getattr(_IZ_YEREL, "sms_kodsuz", False) else "kod_istendi"
                    try:
                        n = _kod_yaz(sayfa, _PTT_KOD_SECICI, kod)
                        uyku(0.8)
                        onay = _kod_onayla(sayfa, _KOD_ONAY_METIN + ("Giriş Yap",)) if n else ""
                    except Exception as _sh:
                        _iz(str(_sh).split("Call log")[0][:110], sayfa)
                        return "kod_istendi"
                    _iz(f"kod {n} kutuya yazıldı" + (f", '{onay}' düğmesine basıldı" if onay else
                                                    " (onay düğmesi yok / etkin değil)"), sayfa)
                    if not n:
                        return "kod_istendi"
                    continue
            if _tur in (1, 4, 10, 25):
                _iz(f"sonuç bekleniyor ({_tur + 1}. sn)", sayfa)
        return "oturum_kurulamadi"
    except Exception as e:
        return f"hata:{str(e)[:150]}"


def ptt_oturum_sagla(zorla: bool = False) -> str:

    kim0 = kimlik_oku("ptt")
    if (not zorla and not (kim0.get("email") and kim0.get("sifre"))
            and not (_NABIZ.get("ptt") or {}).get("var")):

        _d = durum_oku().get("ptt") or {}
        if _d.get("durum") != "sifre_yok" or _d.get("mesaj") != _BILGI_YOK_ILETI:
            durum_yaz("ptt", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
        return "sifre_yok"
    if not cdp_sagla():
        _altyapi_yaz("ptt", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["ptt"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sekmeler = [x for x in ctx.pages if _domain(x.url, bilgi["url"])]
            panel_sekmeleri = [x for x in sekmeler if not _giris_sayfasinda("ptt", x)]
            sayfa = (panel_sekmeleri or sekmeler or [None])[0]
            canli = None
            if sayfa is not None and _ptt_oturum_var_mi(sayfa):
                canli = _ptt_token_canli(sayfa)
                if canli is False:
                    _dustu_isaretle("ptt", "panel açık görünüyor ama token yenilenemiyor (oturum sunucuda bitmiş)")
            if not zorla and canli is not False and sayfa is not None and _ptt_oturum_var_mi(sayfa):
                durum_yaz("ptt", durum="acik", ardisikHata=0, mesaj="")
                _varlik_goster("ptt", sayfa)
                br.close()
                return "zaten_acik"
            izin, neden = ptt_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("ptt", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("ptt")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("ptt", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("ptt")
            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
            except Exception as _sh:
                _sessiz(_sh)
            if (_ptt_oturum_var_mi(sayfa) and not _giris_sayfasinda("ptt", sayfa, _GIRIS_YON_BEKLE_SN)
                    and _ptt_token_canli(sayfa) is not False):
                durum_yaz("ptt", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("ptt")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("ptt", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("ptt")
            sonuc = _izli_giris("ptt", _ptt_giris, sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("ptt", sonuc, _PTT_MESAJ)
    print(f"[bekci] ptt otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("ptt", sonuc)
    return sonuc


KOC_KURAL = dict(OTO_KURAL)
_KURAL_HARITA = {"ty": TY_KURAL, "hb": HB_KURAL, "id": ID_KURAL, "n11": N11_KURAL, "paz": PAZ_KURAL,
                 "ptt": PTT_KURAL, "koc": KOC_KURAL}
_KOC_OTP_BEKLE_SN = 120


_KOC_OTP_ILK_BEKLE_SN = 75
_KOC_KOD_SONUC_BEKLE_SN = 30
_KOC_TIK_ZAMAN_ASIMI_MS = 8000
_KOC_HATA_METIN = ("invalid email or password", "wrong email or password", "incorrect password", "invalid credentials",
                   "şifre hatalı", "hatalı şifre", "şifreniz hatalı", "e-posta veya şifre", "kullanıcı adı veya şifre",
                   "geçersiz şifre", "wrong username or password", "invalid username or password")
_KOC_KOD_HATA_METIN = ("invalid code", "incorrect code", "wrong code", "code is invalid", "code has expired",
                       "geçersiz kod", "hatalı kod", "kodun süresi")


_KOC_USERINFO_JS = ("async()=>{try{const r=await fetch('/mmp/shop/import',{credentials:'include',redirect:'manual'});"
                    "if(r.type==='opaqueredirect'||r.status!==200)return false;"
                    "const t=await r.text();return t.indexOf('id=\"loginForm\"')<0}catch(e){return false}}")
_KOC_HATIRLA_JS = """() => {
  const RE = /30\\s*g[uü]n|30\\s*day|hat[ıi]rla|remember|trust this/i;
  const metin = e => { let t = '';
    if (e.id) { const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l) t += ' ' + l.innerText; }
    const lp = e.closest('label'); if (lp) t += ' ' + lp.innerText;
    t += ' ' + (e.getAttribute('aria-label') || '');
    let u = e.parentElement; for (let i = 0; i < 3 && u; i++, u = u.parentElement) t += ' ' + (u.innerText || '').slice(0, 160);
    return t; };
  for (const e of document.querySelectorAll('input[type=checkbox],[role=checkbox]')) {
    if (!RE.test(metin(e))) continue;
    const durum = () => e.type === 'checkbox' ? !!e.checked : e.getAttribute('aria-checked') === 'true';
    if (!durum()) { (e.closest('label') || e).click(); }
    if (!durum()) { e.click(); }
    return {bulundu: true, isaretli: durum()};
  }
  return {bulundu: false, isaretli: false};
}"""


def koc_deneme_izni(zorla: bool = False, simdi: float | None = None) -> tuple[bool, str]:
    return _deneme_izni("koc", KOC_KURAL, zorla, simdi)


def _koc_oturum_var_mi(sayfa) -> bool:

    try:
        from urllib.parse import urlparse
        u = urlparse(str(sayfa.url or ""))
        if u.hostname != "koctas.mirakl.net" or u.path.startswith(("/login", "/authenticate", "/logout")):
            return False
        try:
            kutu = sayfa.query_selector("input[type=password]")
            if kutu and kutu.is_visible():
                return False
        except Exception as _sh:
            _sessiz(_sh)
        return bool(sayfa.evaluate(_KOC_USERINFO_JS))
    except Exception:
        return False


def _koc_hatirla_tikle(sayfa) -> dict:

    try:
        r = sayfa.evaluate(_KOC_HATIRLA_JS)
        return r if isinstance(r, dict) else {"bulundu": False, "isaretli": False}
    except Exception as _sh:
        _sessiz(_sh)
        return {"bulundu": False, "isaretli": False}


def _koc_tikla(sayfa, metinler) -> str:

    for metin in metinler:
        for sec in (f'button:has-text("{metin}")', f'input[type=submit][value*="{metin}" i]'):
            try:
                d = sayfa.query_selector(sec)
                if d and d.is_visible() and d.is_enabled():
                    d.click(timeout=_KOC_TIK_ZAMAN_ASIMI_MS)
                    return metin
            except Exception as _sh:
                _sessiz(_sh)
    try:
        d = sayfa.query_selector("button[type=submit], input[type=submit]")
        if d and d.is_visible() and d.is_enabled():
            d.click(timeout=_KOC_TIK_ZAMAN_ASIMI_MS)
            return "(submit)"
    except Exception as _sh:
        _sessiz(_sh)
    return ""


def _koc_kod_yeniden_iste(sayfa) -> bool:

    for sec in ('button[value="resend-code"]', 'button:has-text("Yeniden Gönder")', 'button:has-text("Resend")'):
        try:
            d = sayfa.query_selector(sec)
            if d and d.is_visible() and d.is_enabled():
                d.click(timeout=_KOC_TIK_ZAMAN_ASIMI_MS)
                return True
        except Exception as _sh:
            _sessiz(_sh)
    return False


def _koc_kod_asamasi(sayfa, bilgi: dict, istek_ani: float, hatirla: dict, uyku=time.sleep,
                     dogrudan: bool = False) -> str:

    kod_denendi = False
    for _tur in range(60):
        uyku(1)
        if _koc_oturum_var_mi(sayfa):
            return "giris_yapildi"
        if (_gorunur(sayfa, 'iframe[src*="recaptcha/api2/bframe"]')
                or _gorunur(sayfa, 'iframe[title*="reCAPTCHA" i][src*="bframe"]')):
            return "captcha"
        try:
            metin = (sayfa.inner_text("body") or "").lower()
        except Exception:
            metin = ""
        if not kod_denendi and any(k in metin for k in _KOC_HATA_METIN):
            return "sifre_hatali"
        if kod_denendi and any(k in metin for k in _KOC_KOD_HATA_METIN):
            _iz("kod kabul edilmedi", sayfa)
            return "kod_istendi"
        if _tur < 2:
            continue
        kod_kutusu = next((s for s in bilgi["kod_aday"] if _gorunur(sayfa, s)), None)
        if not kod_kutusu:
            if _tur in (3, 8, 15, 30):
                _iz(f"sonuç bekleniyor ({_tur + 1}. sn)", sayfa)
            continue
        if kod_denendi:
            for _b in range(_KOC_KOD_SONUC_BEKLE_SN):
                uyku(1)
                if _koc_oturum_var_mi(sayfa):
                    return "giris_yapildi"
            _iz("kod yazıldı ama panel açılmadı", sayfa)
            return "kod_istendi"
        kod_denendi = True
        durum_yaz("koc", durum="kod_bekleniyor", mesaj="E-posta kodu bekleniyor (posta kutusundan otomatik okunacak)")
        _iz("Mirakl e-posta kodu istiyor", sayfa)
        try:
            from src import mirakl_otp as _mo
            kod = _mo.kod_bekle(istek_ani - 5, azami_sn=_KOC_OTP_ILK_BEKLE_SN if dogrudan else _KOC_OTP_BEKLE_SN)
            if not kod and dogrudan and not _koc_oturum_var_mi(sayfa):
                yeniden_ani = time.time()
                if _koc_kod_yeniden_iste(sayfa):
                    _iz("kod maili gelmedi — 'Yeniden Gönder'e basıldı", sayfa)
                    uyku(2)
                    kod = _mo.kod_bekle(yeniden_ani - 5, azami_sn=_KOC_OTP_BEKLE_SN)
        except SystemExit as e:
            _iz("kod okunamadı: " + str(e)[:100])
            return "kod_gelmedi"
        except Exception as e:
            _iz("kod okunamadı: " + type(e).__name__)
            return "kod_gelmedi"
        if not kod:
            if _koc_oturum_var_mi(sayfa):
                return "giris_yapildi"
            return "kod_gelmedi"
        h2 = _koc_hatirla_tikle(sayfa)
        tiklandi = bool(hatirla.get("isaretli") or h2.get("isaretli"))
        if not tiklandi:
            _iz("'30 gün hatırla' kutusu bulunamadı / işaretlenemedi — kod GÖNDERİLMEDİ", sayfa)
            return "hatirla_yok"
        _iz("'30 gün hatırla' kutusu işaretli")
        try:
            n = _kod_yaz(sayfa, ", ".join(bilgi["kod_aday"]), kod)
            uyku(0.8)
            onay = _kod_onayla(sayfa, tuple(bilgi["dogrula_metin"])) if n else ""
        except Exception as _sh:
            _iz(str(_sh).split("Call log")[0][:110], sayfa)
            return "kod_istendi"
        _iz(f"kod {n} kutuya yazıldı" + (f", '{onay}' düğmesine basıldı" if onay else " (onay düğmesi yok)"), sayfa)
        if not n:
            return "kod_istendi"
    return "oturum_kurulamadi"


def _koc_giris(sayfa, kim: dict, uyku=time.sleep, git_ani: float | None = None) -> str:

    bilgi = MARKETLER["koc"]
    try:
        from urllib.parse import urlparse
        host = urlparse(str(sayfa.url or "")).hostname or ""
        if host not in ("koctas.mirakl.net", "login.mirakl.net"):
            git_ani = time.time()
            sayfa.goto(bilgi["giris_url"], wait_until="domcontentloaded", timeout=30000)
            uyku(4)
        elif host == "koctas.mirakl.net" and not str(sayfa.url or "").rstrip("/").endswith("/login")                 and not _koc_oturum_var_mi(sayfa):
            git_ani = time.time()
            sayfa.goto("https://koctas.mirakl.net/login", wait_until="domcontentloaded", timeout=30000)
            uyku(3)
        if _koc_oturum_var_mi(sayfa):
            _iz("giriş sayfası yerine panel açıldı — oturum zaten açık", sayfa)
            return "giris_yapildi"
        email = None
        kod_ekrani = False
        for _t in range(20):
            email = next((s for s in bilgi["email_aday"] if _gorunur(sayfa, s)), None)
            kod_ekrani = not email and any(_gorunur(sayfa, s) for s in bilgi["kod_aday"])
            if email or kod_ekrani or _koc_oturum_var_mi(sayfa):
                break
            uyku(1)
        if _koc_oturum_var_mi(sayfa):
            return "giris_yapildi"
        if kod_ekrani:
            _iz("Mirakl e-posta/şifre sormadan kod ekranını açtı (SSO açık, 30 gün hatırlama bitmiş)", sayfa)
            return _koc_kod_asamasi(sayfa, bilgi, git_ani if git_ani is not None else time.time(), {}, uyku, dogrudan=True)
        if not email:
            return "form_yok"
        _iz("giriş formu bulundu (e-posta adımı)", sayfa)
        sayfa.fill(email, str(kim["email"]))
        uyku(0.4)
        sifre = next((s for s in bilgi["sifre_aday"] if _gorunur(sayfa, s)), None)
        if not sifre:
            bastim = _koc_tikla(sayfa, bilgi["ileri_metin"])
            if not bastim:
                sayfa.press(email, "Enter")
            _iz("e-posta yazıldı, " + (f"'{bastim}' basıldı" if bastim else "düğme tıklanamadı — Enter'a basıldı"), sayfa)
            for _t in range(20):
                sifre = next((s for s in bilgi["sifre_aday"] if _gorunur(sayfa, s)), None)
                if sifre:
                    break
                uyku(1)
            if not sifre:
                return "form_yok"
            e2 = next((s for s in bilgi["email_aday"] if _gorunur(sayfa, s)), None)
            try:
                if e2 and not sayfa.input_value(e2):
                    sayfa.fill(e2, str(kim["email"]))
            except Exception as _sh:
                _sessiz(_sh)
        _iz("şifre ekranı bulundu", sayfa)
        sayfa.fill(sifre, str(kim["sifre"]))
        uyku(0.4)
        hatirla = _koc_hatirla_tikle(sayfa)
        if hatirla.get("bulundu"):
            _iz("'30 gün hatırla' kutusu " + ("işaretlendi" if hatirla.get("isaretli") else "İŞARETLENEMEDİ"))
        istek_ani = time.time()
        bastim = _koc_tikla(sayfa, bilgi["buton_metin"])
        if not bastim:
            sayfa.press(sifre, "Enter")
        durum_yaz("koc", durum="gonderildi")
        _iz("e-posta + şifre yazıldı, " + (f"'{bastim}' düğmesine basıldı" if bastim else "düğme yok — Enter'a basıldı"))
        return _koc_kod_asamasi(sayfa, bilgi, istek_ani, hatirla, uyku)
    except Exception as e:
        return f"hata:{str(e)[:150]}"


def koc_oturum_sagla(zorla: bool = False) -> str:

    kim0 = kimlik_oku("koc")
    if (not zorla and not (kim0.get("email") and kim0.get("sifre"))
            and not (_NABIZ.get("koc") or {}).get("var")):
        _d = durum_oku().get("koc") or {}
        if _d.get("durum") != "sifre_yok" or _d.get("mesaj") != _BILGI_YOK_ILETI:
            durum_yaz("koc", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
        return "sifre_yok"
    if not cdp_sagla():
        _altyapi_yaz("koc", "cdp_yok")
        return "cdp_yok"
    from playwright.sync_api import sync_playwright
    bilgi = MARKETLER["koc"]
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sekmeler = [x for x in ctx.pages if _domain(x.url, bilgi["url"]) or "login.mirakl.net" in str(x.url or "")]
            panel_sekmeleri = [x for x in sekmeler if not _giris_sayfasinda("koc", x)]
            sayfa = (panel_sekmeleri or sekmeler or [None])[0]
            if not zorla and sayfa is not None and _koc_oturum_var_mi(sayfa):
                durum_yaz("koc", durum="acik", ardisikHata=0, mesaj="")
                _varlik_goster("koc", sayfa)
                br.close()
                return "zaten_acik"
            izin, neden = koc_deneme_izni(zorla)
            if not izin:
                if sayfa is not None:
                    _dustu_isaretle("koc", "bekçi turunda oturum yok bulundu")
                br.close()
                return "beklemede:" + neden
            kim = kimlik_oku("koc")
            if not zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("koc", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("koc")
            if sayfa is None:
                sayfa = ctx.new_page()
            git_ani = time.time()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
                time.sleep(4)
            except Exception as _sh:
                _sessiz(_sh)
            if _koc_oturum_var_mi(sayfa) and not _giris_sayfasinda("koc", sayfa, _GIRIS_YON_BEKLE_SN):
                durum_yaz("koc", durum="acik", ardisikHata=0, mesaj="", denemeAcik=False)
                if not zorla:
                    _hak_iade("koc")
                br.close()
                return "zaten_acik"
            if zorla:
                if not (kim.get("email") and kim.get("sifre")):
                    durum_yaz("koc", durum="sifre_yok", mesaj=_BILGI_YOK_ILETI)
                    br.close()
                    return "sifre_yok"
                _deneme_say("koc")
            sonuc = _izli_giris("koc", lambda s, k: _koc_giris(s, k, git_ani=git_ani), sayfa, kim, zorla)
            br.close()
    except Exception as e:
        sonuc = f"hata:{str(e)[:150]}"
    _sonuc_isle("koc", sonuc, _KOC_MESAJ)
    print(f"[bekci] koc otomatik giriş: {sonuc}", flush=True)
    _gunluk_kisa("koc", sonuc)
    return sonuc


_BILGI_YOK_ILETI = "Giriş bilgisi yok — Ayarlar → Auto Login bölümünden ekleyin"


def kimlik_ozet() -> dict:

    try:
        d = json.loads(OTO_GIRIS_YOL.read_text(encoding="utf-8-sig"))
    except Exception:
        d = {}
    out = {}
    for mk in MARKETLER:
        k = d.get(mk) if isinstance(d, dict) and isinstance(d.get(mk), dict) else {}
        out[mk] = {"email": str(k.get("email") or ""), "sifreVar": bool(k.get("sifre"))}
    return out


def kimlik_goster(market: str) -> str:

    if market not in MARKETLER:
        raise ValueError("bilinmeyen pazaryeri")
    return str((kimlik_oku(market) or {}).get("sifre") or "")


def _kimlik_hedefi() -> Path:

    global OTO_GIRIS_YOL
    hedef = Path(OTO_GIRIS_YOL)
    try:
        icinde = hedef.resolve().is_relative_to(Path(ROOT).resolve())
    except Exception:
        icinde = False
    if icinde:
        return hedef
    if hedef.exists():
        raise ValueError("giriş bilgisi dosyası bu kopyanın dışında (kurulu sürümün dosyası) — buradan yazılmadı")
    OTO_GIRIS_YOL = Path(ROOT) / "data" / "otogiris.json"
    return OTO_GIRIS_YOL


def kimlik_yaz(market: str, email: str, sifre: str) -> None:

    if market not in MARKETLER:
        raise ValueError("bilinmeyen pazaryeri")
    email, sifre = str(email or "").strip(), str(sifre or "")
    if not email:
        raise ValueError("ID (e-posta / kullanıcı adı) gerekli")
    if len(email) > 200 or len(sifre) > 200:
        raise ValueError("değer çok uzun")
    with _DURUM_KILIT:
        hedef = _kimlik_hedefi()
        try:
            d = json.loads(hedef.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            d = {}
        except ValueError:
            raise ValueError("data/otogiris.json okunamıyor (bozuk) — üzerine yazılmadı")
        if not isinstance(d, dict):
            raise ValueError("data/otogiris.json beklenen biçimde değil — üzerine yazılmadı")
        mevcut = d.get(market) if isinstance(d.get(market), dict) else {}
        if not sifre.strip():
            sifre = str(mevcut.get("sifre") or "")
            if not sifre.strip():
                raise ValueError("PW (şifre) gerekli")
        degisti = (str(mevcut.get("email") or ""), str(mevcut.get("sifre") or "")) != (email, sifre)
        d[market] = dict(mevcut, email=email, sifre=sifre)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        gecici = hedef.with_name(hedef.name + ".tmp")
        gecici.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(gecici, hedef)
    m = durum_oku().get(market) or {}


    if degisti:
        durum_yaz(market, kimlikZaman=time.time())
    if m.get("durum") not in ("acik", "captcha", "kod_istendi", "sms_kodsuz", "gonderildi", "kod_bekleniyor",
                              "onay_bekleniyor"):
        if m.get("durum") == "altyapi_hata" or m.get("oturumAcildi"):

            durum_yaz(market, ardisikHata=0, mesaj="Giriş bilgisi kaydedildi — bekçi yeni bilgiyle dener")
        else:
            durum_yaz(market, durum="oturum_kurulamadi", ardisikHata=0,
                      mesaj="Giriş bilgisi kaydedildi — bekçi birkaç saniye içinde yeni bilgiyle dener")
    olay_yaz(market, "kimlik_kaydedildi", mesaj="giriş bilgisi Ayarlar → Auto Login'den güncellendi")
    _UYANDIR.set()


import functools as _functools

_KILIT_BAYAT_SN = 900
_GIRIS_SURUYOR = "beklemede:giriş akışı zaten sürüyor"
_ELLE_SONUC: dict = {}


class _GirisKilidi:

    def __init__(self):
        self._k = _threading.Lock()
        self._sahip = None
        self._z = 0.0

    def al(self, bekle_sn: float = 0.0):

        bitis = time.time() + bekle_sn
        while True:
            with self._k:
                if self._sahip is None or time.time() - self._z > _KILIT_BAYAT_SN:
                    self._sahip, self._z = object(), time.time()
                    return self._sahip
            if time.time() >= bitis:
                return None
            time.sleep(0.25)

    def birak(self, jeton) -> None:
        with self._k:
            if self._sahip is jeton:
                self._sahip = None

    def tutuluyor(self) -> bool:
        with self._k:
            return self._sahip is not None and time.time() - self._z <= _KILIT_BAYAT_SN


_GIRIS_KILIT = {_m: _GirisKilidi() for _m in ("ty", "hb", "id", "n11", "paz", "ptt", "koc")}
_ELLE: dict = {}
_ELLE_BEKLE_SN = 420
_GIRIS_YON_BEKLE_SN = 4


def _giris_sayfasinda(market: str, sayfa, bekle_sn: float = 0.0) -> bool:

    alan, yol = _NABIZ_GIRIS.get(market, ("", ""))
    bitis = time.time() + bekle_sn
    while True:
        u = str(getattr(sayfa, "url", "") or "")
        if alan and alan in u and yol in u:
            return True
        if time.time() >= bitis:
            return False
        try:
            sayfa.wait_for_timeout(500)
        except Exception:
            time.sleep(0.5)


def _cerez_izi(market: str, sayfa) -> str:

    try:
        import hashlib
        if market == "paz":
            adlar, cerezler = set(_PAZ_OTURUM_CEREZ), sayfa.context.cookies(list(_PAZ_HOSTLAR))
        else:
            adlar, cerezler = {MARKETLER[market]["cookie"]}, sayfa.context.cookies(MARKETLER[market]["url"])
        ham = "|".join(sorted(f'{c.get("name")}={c.get("value")}' for c in cerezler if c.get("name") in adlar))
        return hashlib.sha256(ham.encode("utf-8")).hexdigest()[:16] if ham else ""
    except Exception as e:
        _sessiz(e)
        return ""


def _giris_basarili(market: str, sayfa, bas_izi) -> bool:

    var = _paz_oturum_var_mi(sayfa) if market == "paz" else _oturum_var_mi(market, sayfa)
    if not var or bas_izi is None:
        return bool(var)
    if not _giris_sayfasinda(market, sayfa):
        return True
    return _cerez_izi(market, sayfa) != bas_izi


def _deneme_say(market: str) -> None:

    m = durum_oku().get(market) or {}
    gun = time.strftime("%Y-%m-%d")
    durum_yaz(market, sonDeneme=time.time(), sonDenemeOnceki=float(m.get("sonDeneme") or 0), denemeAcik=True, gun=gun,
              denemeKimlikZaman=_KIMLIK_OKUNDU.get(market, 0.0),
              gunlukDeneme=(int(m.get("gunlukDeneme") or 0) + 1) if m.get("gun") == gun else 1)


def _ag_hatasi_mi(sonuc) -> bool:

    s = str(sonuc or "")
    return s.startswith("hata:") and ("net::ERR_" in s or s.startswith("hata:Page.goto"))


_ALTYAPI_ISARET = ("connect_over_cdp", "Target page, context or browser has been closed", "Target closed",
                   "BrowserContext.new_page", "net::ERR_", "Chrome yanıt")


def _sonuc_sinifi(sonuc) -> str:

    s = str(sonuc or "")
    if not s or s.startswith("beklemede:") or s == "sifre_yok":
        return "deneme_yok"
    if s in ("giris_yapildi", "zaten_acik"):
        return "basarili"
    kod = s.partition(":")[0]
    if kod == "sifre_hatali":
        return "dur_sifre"
    if kod == "captcha":
        return "dur_captcha"
    if kod in ("sms_kodsuz", "kod_istendi"):
        return "dur_kod"
    if s == "cdp_yok" or _ag_hatasi_mi(s) or any(i in s for i in _ALTYAPI_ISARET):
        return "altyapi"
    return "gercek_hata"


def _sonuc_kodu(sonuc) -> str:

    s = str(sonuc or "")
    if s.startswith("hata:"):
        return "oturum_kurulamadi"
    return s.partition(":")[0] or s


def _bayat_bekleyen_temizle() -> None:

    try:
        d = durum_oku()
        for mk in ("ty", "hb", "id", "n11", "paz", "ptt", "koc"):
            if (d.get(mk) or {}).get("durum") in ("gonderildi", "onay_bekleniyor", "kod_bekleniyor"):
                durum_yaz(mk, durum="oturum_kurulamadi",
                          mesaj="Giriş akışı yarıda kaldı (sunucu yeniden başladı) — 'Giriş Yap' ile yeniden başlatın")
    except Exception as e:
        _sessiz(e)


def _tekil(market: str, f):

    @_functools.wraps(f)
    def sarili(zorla: bool = False) -> str:
        kilit = _GIRIS_KILIT[market]
        jeton = kilit.al(_ELLE_BEKLE_SN if zorla else 0)
        if jeton is None:
            if zorla:
                _ELLE_SONUC[market] = {"sonuc": "baslatilamadi", "z": round(time.time(), 1)}
                olay_yaz(market, "elle_giris", sonuc="başlatılamadı",
                         mesaj="süren giriş akışı %d sn içinde bitmedi" % _ELLE_BEKLE_SN)
                return "hata:süren giriş akışı bitmedi"
            return _GIRIS_SURUYOR
        try:
            sonuc = f(zorla)
        finally:
            kilit.birak(jeton)
        if zorla:
            _ELLE_SONUC[market] = {"sonuc": str(sonuc).split(":")[0], "z": round(time.time(), 1)}
            olay_yaz(market, "elle_giris", sonuc=str(sonuc).split(":")[0],
                     mesaj="panel açıldı, oturum zaten açıktı — giriş gerekmedi" if sonuc == "zaten_acik" else None)
        return sonuc
    return sarili


ty_oturum_sagla = _tekil("ty", ty_oturum_sagla)
hb_oturum_sagla = _tekil("hb", hb_oturum_sagla)
id_oturum_sagla = _tekil("id", id_oturum_sagla)
n11_oturum_sagla = _tekil("n11", n11_oturum_sagla)
paz_oturum_sagla = _tekil("paz", paz_oturum_sagla)
ptt_oturum_sagla = _tekil("ptt", ptt_oturum_sagla)
koc_oturum_sagla = _tekil("koc", koc_oturum_sagla)


def elle_giris_baslat(market: str) -> tuple[bool, str]:

    if market not in _GIRIS_KILIT:
        return False, "bilinmeyen pazaryeri"
    t = _ELLE.get(market)
    if t is not None and t.is_alive():
        return True, "Giriş zaten başlatıldı, sürüyor — bitince yeniden basabilirsiniz"
    t = _threading.Thread(target=globals()[market + "_oturum_sagla"], kwargs={"zorla": True},
                          daemon=True, name=market + "-giris-elle")
    _ELLE[market] = t
    t.start()
    return True, ""


def elle_durum() -> dict:

    out = {}
    for mk in _GIRIS_KILIT:
        t = _ELLE.get(mk)
        k = dict(_ELLE_SONUC.get(mk) or {})
        k["suruyor"] = bool(t is not None and t.is_alive())
        out[mk] = k
    return out


def cdp_yasiyor() -> bool:
    try:
        urllib.request.urlopen(CDP + "/json/version", timeout=2)
        return True
    except Exception:
        return False


_CHROME_BASLATMA = {"z": 0.0}
_CHROME_SOGUMA_SN = 120


def cdp_sagla(bekle_sn: int = 30) -> bool:

    if cdp_yasiyor():
        return True
    if time.time() - float(_CHROME_BASLATMA["z"]) < _CHROME_SOGUMA_SN:
        print("[bekci] Chrome az önce başlatıldı — ikinci kopya açılmadı, açılması bekleniyor", flush=True)
        for _ in range(int(bekle_sn / 1.5)):
            time.sleep(1.5)
            if cdp_yasiyor():
                return True
        return False
    try:
        subprocess.Popen(
            [CHROME, "--remote-debugging-port=9222", f"--user-data-dir={PROFIL}",
             "--no-first-run", "--no-default-browser-check", "--window-size=1400,900",


             "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
             "--disable-backgrounding-occluded-windows",


             *(["--window-position=-32000,-32000"]
               if os.environ.get("KOKPIT_CHROME_GIZLI") == "1" else []),
             "https://merchant.hepsiburada.com/v2/dashboard"],
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    except Exception as e:
        print(f"[bekci] Chrome başlatılamadı: {e}", flush=True)
        return False
    _CHROME_BASLATMA["z"] = time.time()
    olay_yaz("chrome", "baslatildi", mesaj="Chrome yanıt vermiyordu / kapalıydı — bekçi profille yeniden başlattı")
    for _ in range(int(bekle_sn / 1.5)):
        time.sleep(1.5)
        if cdp_yasiyor():
            return True
    return False


_KIMLIK_OKUNDU: dict = {}


def kimlik_oku(market: str) -> dict:
    try:
        _KIMLIK_OKUNDU[market] = float((durum_oku().get(market) or {}).get("kimlikZaman") or 0)
    except Exception as _sh:
        _sessiz(_sh)
    try:

        d = json.loads(OTO_GIRIS_YOL.read_text(encoding="utf-8-sig"))
        return (d.get(market) or {})
    except Exception:
        return {}


def _oturum_var_mi(market: str, sayfa) -> bool:
    bilgi = MARKETLER[market]
    try:
        if any(c.get("name") == bilgi["cookie"] for c in sayfa.context.cookies(bilgi["url"])):
            return True
    except Exception as _sh:
        _sessiz(_sh)
    try:
        cookie_ham = sayfa.evaluate("() => document.cookie") or ""
        if bilgi["cookie"] in cookie_ham:
            return True
    except Exception as _sh:
        _sessiz(_sh)
    return False


def _formu_doldur_ve_gonder(market: str, sayfa) -> str:

    bilgi = MARKETLER[market]
    if not bilgi.get("oto_doldur", True):
        print(f"[bekci] {market}: oturum düşmüş — otomatik form doldurma KAPALI "
              "(KURALLAR kural 5); panele elle giriş yapın", flush=True)
        return "elle_giris_gerekli"
    kim = kimlik_oku(market)
    if not kim.get("sifre"):
        return "sifre_yok"
    try:
        import time as _t

        def _kutu(seciler, bekle_sn=2):
            for _ in range(int(bekle_sn * 2)):
                for sec in seciler:
                    try:
                        aday = sayfa.query_selector(sec)
                        if aday and aday.is_visible():
                            return aday
                    except Exception as _sh:
                        _sessiz(_sh)
                        continue
                _t.sleep(0.5)
            return None

        def _tusa_bas(metinler):
            for metin in metinler:
                for sec in [f'button:has-text("{metin}")', 'button[type=submit]',
                            'input[type=submit]']:
                    try:
                        btn = sayfa.query_selector(sec)
                        if btn and btn.is_visible():
                            btn.click()
                            return True
                    except Exception as _sh:
                        _sessiz(_sh)
                        continue
            return False


        email_kutu = _kutu(bilgi["email_aday"] + ['input[name=username]'])
        if email_kutu and kim.get("email"):
            email_kutu.fill(str(kim["email"]))
            _t.sleep(0.4)
            _tusa_bas(bilgi["buton_metin"]) or email_kutu.press("Enter")
            _t.sleep(3.5)

        sifre_kutu = _kutu(bilgi["sifre_aday"], bekle_sn=5)
        if not sifre_kutu:
            return "form_yok"
        sifre_kutu.fill(str(kim["sifre"]))
        _t.sleep(0.4)
        _tusa_bas(bilgi["buton_metin"]) or sifre_kutu.press("Enter")
        return "gonderildi"
    except Exception as e:
        return f"hata:{e}"


def oturum_sagla(market: str) -> str:

    if not cdp_sagla():
        return "cdp_yok"
    bilgi = MARKETLER[market]
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            ctx = br.contexts[0]
            sayfa = next((x for x in ctx.pages if _domain(x.url, bilgi["url"])), None)

            if sayfa is not None and _oturum_var_mi(market, sayfa):
                br.close()
                return "zaten_acik"

            import time as _t
            simdi = _t.time()
            if simdi - _MUDAHALE_ZAMANI.get(market, 0) < 1800:
                br.close()
                return "beklemede"
            _MUDAHALE_ZAMANI[market] = simdi

            if sayfa is None:
                sayfa = ctx.new_page()
            try:
                sayfa.goto(bilgi["url"], wait_until="domcontentloaded", timeout=30000)
            except Exception as _sh:
                _sessiz(_sh)
            _t.sleep(5)
            if _oturum_var_mi(market, sayfa):
                br.close()
                return "zaten_acik"
            sonuc = _formu_doldur_ve_gonder(market, sayfa)
            if sonuc == "gonderildi":
                for _ in range(20):
                    _t.sleep(1.5)
                    if _oturum_var_mi(market, sayfa):
                        br.close()
                        return "giris_yapildi"
                br.close()
                return "oturum_kurulamadi"
            br.close()
            return sonuc
    except Exception as e:
        return f"hata:{e}"


_MUDAHALE_ZAMANI: dict = {}


def _domain(url, hedef_url) -> bool:
    try:
        from urllib.parse import urlparse
        return urlparse(url or "").netloc == urlparse(hedef_url).netloc
    except Exception:
        return False


_GIRIS_SAYFASI = {"ty": ("partner.trendyol.com", "/auth/login"),
                  "hb": ("merchant.hepsiburada.com", "/v2/auth"),
                  "paz": ("isortagimgiris.pazarama.com", "/Account/Login"),
                  "id": ("satici.idefix.com", "/auth/login"),
                  "ptt": ("merchant.pttavm.com", "/magaza-giris"),
                  "koc": ("koctas.mirakl.net", "/login")}


def _fazla_giris_sekmelerini_kapat(ac=None) -> int:

    ac = ac or urllib.request.urlopen
    kapanan = 0
    try:
        with ac(CDP + "/json/list", timeout=6) as r:
            hedefler = json.loads(r.read().decode("utf-8"))
        for alan, yol in _GIRIS_SAYFASI.values():
            ayni = [h for h in hedefler if h.get("type") == "page"
                    and alan in str(h.get("url") or "") and yol in str(h.get("url") or "")]
            for h in ayni[1:]:
                try:
                    with ac(CDP + "/json/close/" + str(h.get("id")), timeout=6) as r:
                        r.read()
                    kapanan += 1
                except Exception as e:
                    _sessiz(e)
        if kapanan:
            print(f"[bekci] sekme hijyeni: {kapanan} fazla giriş sekmesi kapatıldı", flush=True)
    except Exception as e:
        _sessiz(e)
    return kapanan


_KILIT_DURUMLARI = ("sifre_hatali", "captcha", "kod_istendi", "sms_kodsuz")


def _altyapi_yaz(market: str, sonuc) -> None:

    try:
        m = durum_oku().get(market) or {}
        simdi = time.time()
        ek = {"sonAltyapiHata": simdi, "altyapiHataSayisi": int(m.get("altyapiHataSayisi") or 0) + 1, "denemeAcik": False}
        if m.get("denemeAcik"):
            ek["sonDeneme"] = float(m.get("sonDenemeOnceki") or 0)
            ek["gunlukDeneme"] = max(0, int(m.get("gunlukDeneme") or 0) - 1)
        if m.get("durum") in _KILIT_DURUMLARI:
            durum_yaz(market, altyapiNot=_altyapi_mesaj(sonuc), **ek)
        else:
            durum_yaz(market, durum="altyapi_hata", mesaj=_altyapi_mesaj(sonuc), **ek)
    except Exception as e:
        _sessiz(e)


def _altyapi_mesaj(sonuc: str) -> str:

    s = str(sonuc or "")
    if s == "cdp_yok":
        return "Sunucudaki Chrome başlatılamadı / 9222 yanıt vermiyor — giriş DENENEMEDİ; 2 dk sonra yeniden denenir"
    if "net::ERR_" in s:
        return ("Sunucudan pazaryerine ulaşılamadı (internet / DNS kesintisi) — giriş DENENEMEDİ; "
                "2 dk sonra kendiliğinden yeniden denenir")
    if "Target page, context or browser has been closed" in s or "Target closed" in s or "BrowserContext.new_page" in s:
        return ("Sunucudaki Chrome sekmesi / bağlamı kapandı (Chrome yeniden başlamış olabilir) — giriş DENENEMEDİ; "
                "2 dk sonra yeniden denenir")
    if s.startswith("hata:Page.goto"):
        return "Pazaryeri sayfası açılamadı (ağ / zaman aşımı) — giriş DENENEMEDİ; 2 dk sonra yeniden denenir"
    if "connect_over_cdp" in s or "Timeout" in s or "CDP" in s or "Chrome yanıt" in s:
        return ("Sunucudaki Chrome'a bağlanılamadı (yanıt vermedi) — giriş DENENEMEDİ; "
                "2 dk sonra yeniden denenir")
    return "Tarayıcı hatası — giriş denenemedi: " + s[5:110]


_SIFRE_HATALI_ILETI = "Şifre / kullanıcı adı kabul edilmedi — Ayarlar → Auto Login bölümünden düzeltip 'Giriş Yap'"
_FORM_YOK_ILETI = "Giriş formu bulunamadı (sayfa değişmiş olabilir)"
_TY_MESAJ = {"sifre_hatali": _SIFRE_HATALI_ILETI,
             "captcha": "reCAPTCHA çıktı — sunucudaki Chrome'dan elle giriş yapın",
             "onay_gelmedi": "Telefondan onay gelmedi (5 dk)",
             "form_yok": _FORM_YOK_ILETI}
_HB_MESAJ = {"sifre_hatali": _SIFRE_HATALI_ILETI,
             "captcha": "reCAPTCHA çıktı — sunucudaki Chrome'dan elle giriş yapın",
             "oturum_kurulamadi": "Form gönderildi ama oturum kurulamadı (40 sn)",
             "form_yok": _FORM_YOK_ILETI}
_ID_MESAJ = {"sifre_hatali": _SIFRE_HATALI_ILETI,
             "captcha": "reCAPTCHA çıktı — sunucudaki Chrome'dan elle giriş yapın",
             "otp_gelmedi": "SMS gelmedi (150 sn) — SmsForwarder ayarlı mı bakın",
             "oturum_kurulamadi": "Kod girildi ama oturum kurulamadı",
             "form_yok": _FORM_YOK_ILETI}
_N11_MESAJ = {"sifre_hatali": _SIFRE_HATALI_ILETI,
              "captcha": "reCAPTCHA çıktı — sunucudaki Chrome'dan elle giriş yapın",
              "otp_gelmedi": "Kod istendi ama SMS 180 sn'de köprüye düşmedi — telefondaki SmsForwarder'a bakın",
              "sms_kodsuz": "N11 SMS'i geldi ama içinde KOD yok — telefondaki SmsForwarder N11 kuralı ileti metnini göndermeli",
              "oturum_kurulamadi": "Giriş gönderildi ama oturum açılmadı — ayrıntı 'günlük'te",
              "form_yok": _FORM_YOK_ILETI}
_PAZ_MESAJ = {"sifre_hatali": _SIFRE_HATALI_ILETI,
              "captcha": "Güvenlik doğrulaması çıktı — sunucudaki Chrome'dan elle giriş yapın",
              "telefon_yok": "Şifre kabul edildi ama telefon seçilemedi",
              "sms_istenemedi": "Numara seçildi ama Pazarama kod göndermedi",
              "otp_formu_yok": "Kod penceresi açıldı ama 6 kod kutusu bulunamadı",
              "otp_gelmedi": "Kod istendi ama SMS 180 sn'de köprüye düşmedi — telefondaki SmsForwarder'a bakın",
              "oturum_kurulamadi": "Kod girildi ama oturum kurulamadı",
              "form_yok": _FORM_YOK_ILETI}
_PTT_MESAJ = {"sifre_hatali": _SIFRE_HATALI_ILETI,
              "captcha": "reCAPTCHA sorusu çıktı — sunucudaki Chrome'dan elle giriş yapın",
              "kod_istendi": "PTT giriş için kod / doğrulama istedi ama SMS köprüsünden okunamadı ya da kabul "
                             "edilmedi — ekranı 'günlük'te. Sunucudaki Chrome'dan elle giriş yapın",
              "sms_kodsuz": "PTT SMS'i geldi ama içinde KOD yok — telefondaki SmsForwarder kuralı ileti metnini göndermeli",
              "oturum_kurulamadi": "Giriş gönderildi ama panel açılmadı — ayrıntı 'günlük'te",
              "form_yok": _FORM_YOK_ILETI}
_KOC_MESAJ = {"sifre_hatali": "Şifre / e-posta kabul edilmedi — Ayarlar → Auto Login bölümünden düzeltip 'Giriş Yap'",
              "captcha": "doğrulama sorusu çıktı — sunucudaki Chrome'dan elle giriş yapın",
              "kod_istendi": "Mirakl kodu istedi ama kod kabul edilmedi / ekran değişmedi — ekranı 'günlük'te",
              "kod_gelmedi": "Mirakl e-posta kodu posta kutusundan okunamadı (data/imap_otp.json ya da mail gelmedi)",
              "hatirla_yok": "'30 gün boyunca bu cihazı hatırla' kutusu işaretlenemedi — tiksiz giriş yapılmaz; 'günlük'e bakın",
              "oturum_kurulamadi": "Giriş gönderildi ama panel açılmadı — ayrıntı 'günlük'te",
              "form_yok": _FORM_YOK_ILETI}


def _sonuc_isle(market: str, sonuc, mesajlar: dict | None = None) -> str:

    sinif = _sonuc_sinifi(sonuc)
    s = str(sonuc or "")
    try:
        if sinif == "deneme_yok":
            return sinif
        if sinif == "basarili":
            durum_yaz(market, durum="acik", ardisikHata=0, altyapiHataSayisi=0, mesaj="", sonBasari=time.time(),
                      sonGiris=time.strftime("%Y-%m-%d %H:%M"), denemeAcik=False)
            return sinif
        if sinif == "altyapi":
            _altyapi_yaz(market, s)
            return sinif
        kod_ = _sonuc_kodu(s)
        if s.startswith("hata:"):
            mesaj = "Giriş akışı hata verdi — " + s[5:110]
        else:
            mesaj = (mesajlar or {}).get(kod_, kod_)
            ayrinti = s.partition(":")[2]
            if ayrinti:
                mesaj = f"{mesaj} — {ayrinti[:90]}"
        ek = {"altyapiHataSayisi": 0, "denemeAcik": False}
        if sinif == "gercek_hata":
            ek["ardisikHata"] = int((durum_oku().get(market) or {}).get("ardisikHata") or 0) + 1
        durum_yaz(market, durum=kod_, mesaj=mesaj, **ek)
    except Exception as e:
        _sessiz(e)
    return sinif


def _bekleme_yaz(market: str, sonuc) -> None:

    try:
        s = str(sonuc or "")
        neden, sonraki, saat = "", 0, ""


        if s.startswith("beklemede:") or _sonuc_sinifi(s) in ("gercek_hata", "dur_sifre", "dur_captcha", "dur_kod"):
            plan = _deneme_plani(market, _KURAL_HARITA.get(market) or OTO_KURAL)
            if not plan["izin"]:
                neden, sonraki, saat = plan["neden"], plan["sonraki"], plan["sonrakiSaat"]
            elif s.startswith("beklemede:"):
                neden, sonraki, saat = s[len("beklemede:"):], 0, "şimdi"
        m = durum_oku().get(market) or {}
        if str(m.get("bekleme") or "") == neden and float(m.get("sonrakiDeneme") or 0) == float(sonraki):
            return
        durum_yaz(market, bekleme=neden, sonrakiDeneme=sonraki, sonrakiDenemeSaat=saat)
        if neden:
            print(f"[bekci] {market}: sonraki deneme {saat} — {neden}", flush=True)
    except Exception as e:
        _sessiz(e)


NABIZ_ARALIK_SN = 30


_NABIZ_YOK_ESIK = 3
_OLAY_AZAMI = 2500
_OLAY_KILIT = _threading.Lock()
_UYANDIR = _threading.Event()
_NABIZ: dict = {}
_SON_EYLEM: dict = {}
_NABIZ_CEREZ = {"ty": (("auth_token",), "trendyol.com"), "hb": (("t_token",), "hepsiburada.com"),
                "n11": (("so_auth_cookie",), "n11.com"),
                "paz": (tuple(sorted(_PAZ_OTURUM_CEREZ)), "pazarama.com"),

                "ptt": (("accessToken", "refreshToken"), "pttavm.com")}
_NABIZ_GIRIS = dict(_GIRIS_SAYFASI, n11=("so.n11.com", "/selleroffice/login"))

_NABIZ_ID_JS = ("(()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');"
                "const t=(JSON.parse(o.auth||'{}').token)||'';if(!t)return 0;"
                "try{return Number(JSON.parse(atob(t.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'))).exp)||1}"
                "catch(e){return 1}}catch(e){return 0}})()")
_NABIZ_PAZ_JS = ("(()=>{try{for(const s of [sessionStorage,localStorage])for(let i=0;i<s.length;i++){"
                 "const k=String(s.key(i));if(k.indexOf('oidc.user:')===0){"
                 "try{return Number(JSON.parse(s.getItem(k)).expires_at)||1}catch(e){return 1}}}}catch(e){}return 0})()")


def _olay_yol() -> Path:
    return DURUM_YOL.parent / "oturum_olaylari.jsonl"


def _saat(z) -> str:

    try:
        return time.strftime("%d.%m %H:%M", time.localtime(float(z))) if z and float(z) > 1 else ""
    except (TypeError, ValueError, OSError):
        return ""


def _dk(simdi: float, z) -> int | None:

    try:
        return int(round((simdi - float(z)) / 60)) if z and float(z) > 1 else None
    except (TypeError, ValueError):
        return None


def olay_yaz(market: str, tur: str, **ayrinti) -> None:

    try:
        kayit = {"z": round(time.time(), 1), "zaman": time.strftime("%d.%m %H:%M:%S"), "market": market, "tur": tur}
        for k, v in ayrinti.items():
            if v is not None and v != "":
                kayit[k] = _iz_temizle(v)
        with _OLAY_KILIT:
            yol = _olay_yol()
            yol.parent.mkdir(parents=True, exist_ok=True)
            with open(yol, "a", encoding="utf-8") as f:
                f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
            if yol.stat().st_size > 1_500_000:
                satirlar = yol.read_text(encoding="utf-8").splitlines()[-_OLAY_AZAMI:]
                gecici = yol.with_name(yol.name + ".tmp")
                gecici.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
                os.replace(gecici, yol)
        if tur not in ("dokunus", "cerez_uzadi"):
            ek = " ".join(f"{k}={kayit[k]}" for k in ayrinti if k in kayit)
            print(f"[nabiz] {market}: {tur}" + (f" | {ek}" if ek else ""), flush=True)
    except Exception as e:
        _sessiz(e)


def olay_oku(market: str = "", adet: int = 60) -> list:

    out: list = []
    try:
        yol = _olay_yol()
        if not yol.exists():
            return out
        azami = max(1, min(int(adet or 60), 400))
        for satir in reversed(yol.read_text(encoding="utf-8").splitlines()):
            if not satir.strip():
                continue
            try:
                k = json.loads(satir)
            except ValueError:
                continue
            if market and k.get("market") not in (market, "chrome"):
                continue
            out.append(k)
            if len(out) >= azami:
                break
    except Exception as e:
        _sessiz(e)
    return out


def olay_ozet(market: str) -> dict:

    o = {"dusus": 0, "acilis": 0, "dokunus": 0, "yenileme": 0, "uzama_dokunus": 0, "uzama_yenileme": 0,
         "uzama_kendiliginden": 0, "omur_dk": [], "son_dusus": None, "ilk_kayit": ""}
    try:
        for k in reversed(olay_oku(market, 400)):
            if k.get("market") != market:
                continue
            o["ilk_kayit"] = o["ilk_kayit"] or str(k.get("zaman") or "")
            tur = k.get("tur")
            if tur == "dustu":
                o["dusus"] += 1
                o["son_dusus"] = {a: k.get(a) for a in ("zaman", "neden", "omur_dk", "son_dokunus_dk", "son_yenileme_dk")
                                  if k.get(a) is not None}
                if isinstance(k.get("omur_dk"), (int, float)):
                    o["omur_dk"].append(k["omur_dk"])
            elif tur == "acildi":
                o["acilis"] += 1
            elif tur == "dokunus":
                o["dokunus"] += 1
            elif tur == "yenileme":
                o["yenileme"] += 1
            elif tur == "cerez_uzadi":
                ard = str(k.get("ardindan") or "")
                anahtar = ("uzama_dokunus" if ard.startswith("panele dokunuş")
                           else "uzama_yenileme" if ard.startswith("canlı tutma") else "uzama_kendiliginden")
                o[anahtar] += 1
        o["omur_dk"] = o["omur_dk"][-12:]
    except Exception as e:
        _sessiz(e)
    return o


def _cdp_ws(ws_url: str, yontem: str, params: dict | None = None, zaman_asimi: float = 5.0) -> dict:

    import websocket
    ws = websocket.create_connection(ws_url, timeout=zaman_asimi, suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": yontem, "params": params or {}}))
        bitis = time.time() + zaman_asimi
        while time.time() < bitis:
            c = json.loads(ws.recv())
            if c.get("id") == 1:
                if "error" in c:
                    raise RuntimeError(str(c["error"])[:120])
                return c.get("result") or {}
        raise TimeoutError("CDP yanıtı gelmedi")
    finally:
        try:
            ws.close()
        except Exception as e:
            _sessiz(e)


def _jwt_bitis(deger) -> float:

    try:
        p = str(deger or "").split(".")
        if len(p) != 3:
            return 0.0
        import base64
        return float(json.loads(base64.urlsafe_b64decode(p[1] + "=" * (-len(p[1]) % 4))).get("exp") or 0)
    except Exception:
        return 0.0


def _nabiz_oku(ac=None, cdp=None) -> dict:

    from urllib.parse import urlparse
    ac = ac or urllib.request.urlopen
    cdp = cdp or _cdp_ws
    with ac(CDP + "/json/version", timeout=4) as r:
        tarayici_ws = str(json.loads(r.read().decode("utf-8")).get("webSocketDebuggerUrl") or "")
    with ac(CDP + "/json/list", timeout=6) as r:
        sayfalar = [h for h in json.loads(r.read().decode("utf-8")) if h.get("type") == "page"]
    cerezler = cdp(tarayici_ws, "Storage.getCookies").get("cookies") or []
    out: dict = {"_ws": tarayici_ws.rsplit("/", 1)[-1][:12]}
    for market in ("ty", "hb", "id", "n11", "paz", "ptt", "koc"):
        alan = urlparse(MARKETLER[market]["url"]).netloc
        g_alan, g_yol = _NABIZ_GIRIS.get(market, ("", ""))
        giris = [h for h in sayfalar if g_alan and g_alan in str(h.get("url") or "") and g_yol in str(h.get("url") or "")]
        panel = [h for h in sayfalar if h not in giris and urlparse(str(h.get("url") or "")).netloc == alan]
        var, bitis = False, 0.0
        if market in _NABIZ_CEREZ:
            adlar, etki = _NABIZ_CEREZ[market]
            for c in cerezler:
                if c.get("name") in adlar and str(c.get("domain") or "").lstrip(".").endswith(etki):
                    var = True
                    son = float(c.get("expires") or 0)
                    bitis = max(bitis, _jwt_bitis(c.get("value")) or (son if son > 1 else 0.0))
        if market == "n11" and giris and not panel:
            var = False
        if market == "koc":
            var = True if panel else (False if giris else None)
        if market == "ptt":
            var = (var and bool(panel)) if (panel or giris) else None
        if market in ("id", "paz"):
            if not panel:
                var = None if market == "id" else var
            else:
                try:
                    n = float(cdp(panel[0]["webSocketDebuggerUrl"], "Runtime.evaluate",
                                  {"expression": _NABIZ_ID_JS if market == "id" else _NABIZ_PAZ_JS,
                                   "returnByValue": True}).get("result", {}).get("value") or 0)
                    if market == "id":
                        var, bitis = n > 0, (n if n > 1 else 0.0)
                    else:
                        var, bitis = bool(var or n > 0), max(bitis, n if n > 1 else 0.0)
                except Exception as e:
                    _sessiz(e)
                    var = None if market == "id" else var
        out[market] = {"var": var, "bitis": bitis, "sekme": "panel" if panel else ("giris" if giris else "yok")}
    return out


def _cerez_araliginda(market: str, sayfa) -> bool:

    try:
        n = _NABIZ.get(market) or {}
        return (bool(n.get("var")) and time.time() - float(n.get("z") or 0) <= 3 * NABIZ_ARALIK_SN
                and not _giris_sayfasinda(market, sayfa))
    except Exception as e:
        _sessiz(e)
        return False


def _hak_iade(market: str) -> None:

    try:
        d = durum_oku().get(market) or {}
        if int(d.get("gunlukDeneme") or 0) > 0:
            durum_yaz(market, gunlukDeneme=int(d["gunlukDeneme"]) - 1)
    except Exception as e:
        _sessiz(e)


def _dustu_isaretle(market: str, neden: str) -> bool:

    try:
        if (durum_oku().get(market) or {}).get("durum") != "acik":
            return False
        durum_yaz(market, durum="dustu", _neden=neden,
                  mesaj="Oturum %s'de düştü (%s) — otomatik giriş hemen denenecek (başarısız olursa 10 dk → 30 dk → 1 sa → 2 sa → 4 sa)"
                        % (time.strftime("%H:%M"), neden))
        return True
    except Exception as e:
        _sessiz(e)
        return False


def _nabiz_isle(okuma: dict | None, simdi: float | None = None) -> list:

    out: list = []
    simdi = time.time() if simdi is None else simdi
    if okuma is None:
        _NABIZ["_cdp_hata"] = int(_NABIZ.get("_cdp_hata") or 0) + 1
        if _NABIZ["_cdp_hata"] == 3:
            olay_yaz("chrome", "yanit_yok", mesaj="Sunucudaki Chrome 3 nabızdır yanıt vermiyor")
            out.append(("chrome", "yanit_yok"))
        return out
    if int(_NABIZ.get("_cdp_hata") or 0) >= 3:
        olay_yaz("chrome", "yanit_geldi")
        out.append(("chrome", "yanit_geldi"))
    _NABIZ["_cdp_hata"] = 0
    yeniden = bool(_NABIZ.get("_ws")) and okuma.get("_ws") != _NABIZ.get("_ws")
    if yeniden:
        olay_yaz("chrome", "yeniden_basladi", mesaj="Chrome yeniden başlamış — kalıcı olmayan oturum çerezleri silinir")
        out.append(("chrome", "yeniden_basladi"))
    _NABIZ["_ws"] = okuma.get("_ws")
    durumlar = durum_oku()
    for market in ("ty", "hb", "id", "n11", "paz", "ptt", "koc"):
        yeni = okuma.get(market)
        if not isinstance(yeni, dict) or yeni.get("var") is None:
            continue
        d = durumlar.get(market) or {}
        eski = _NABIZ.get(market) or {"var": d.get("durum") == "acik", "bitis": 0.0, "sekme": yeni.get("sekme")}
        if (eski.get("var") and not yeni["var"] and not yeniden and yeni.get("sekme") != "giris"
                and int(eski.get("yok") or 0) + 1 < _NABIZ_YOK_ESIK):

            _NABIZ[market] = dict(eski, yok=int(eski.get("yok") or 0) + 1, z=simdi)
            continue
        _NABIZ[market] = dict(yeni, z=simdi, yok=0)
        if eski.get("var") and not yeni["var"]:
            neden = ("Chrome yeniden başladı, oturum çerezi gitti" if yeniden
                     else "sekme giriş sayfasına düştü" if yeni.get("sekme") == "giris"
                     else "oturum çerezi / jetonu kayboldu")
            if _dustu_isaretle(market, neden):
                _UYANDIR.set()
                out.append((market, "dustu"))
        elif not eski.get("var") and yeni["var"] and d.get("durum") != "acik":
            olay_yaz(market, "cerez_geldi", mesaj="oturum çerezi / jetonu göründü (elle giriş?) — bekçi doğrulayacak")
            _UYANDIR.set()
            out.append((market, "cerez_geldi"))
        if (yeni["var"] and yeni.get("sekme") == "giris" and eski.get("sekme") != "giris"
                and d.get("durum") == "acik"):
            olay_yaz(market, "supheli", mesaj="çerez duruyor ama sekme giriş sayfasına düştü — bekçi doğrulayacak")
            _UYANDIR.set()
            out.append((market, "supheli"))
        if (yeni["var"] and eski.get("var") and float(yeni.get("bitis") or 0) > 1 and float(eski.get("bitis") or 0) > 1
                and float(yeni["bitis"]) - float(eski["bitis"]) > 60):
            ey = _SON_EYLEM.get(market)
            ard = ey[1] if ey and simdi - ey[0] <= 150 else "kendiliğinden (panelin kendi tazelemesi / veri çekimi)"
            olay_yaz(market, "cerez_uzadi", onceki_bitis=_saat(eski["bitis"]), yeni_bitis=_saat(yeni["bitis"]),
                     uzama_dk=int(round((float(yeni["bitis"]) - float(eski["bitis"])) / 60)), ardindan=ard)
            out.append((market, "cerez_uzadi"))
    return out


def nabiz_dongusu(aralik_sn: int = NABIZ_ARALIK_SN):

    print(f"[nabiz] oturum nabzı başladı ({aralik_sn} sn'de bir; pazaryerine istek atmaz)", flush=True)
    while True:
        try:
            try:
                okuma = _nabiz_oku()
            except Exception as e:
                _sessiz(e)
                okuma = None
            _nabiz_isle(okuma)
        except Exception as e:
            _sessiz(e)
        time.sleep(aralik_sn)


def hepsini_sagla() -> dict:

    sonuc = {}
    _fazla_giris_sekmelerini_kapat()
    import pathlib as _pl


    hb_flag = (_pl.Path(__file__).resolve().parent.parent / "data" / "hb_pause.flag").exists()
    if hb_flag:
        print("[bekci] HB veri trafiği duraklı (flag) — yalnız kurallı oto-giriş devrede",
              flush=True)
    MARKET_AKTIF = MARKETLER
    for market in MARKET_AKTIF:
        if market == "ty":
            sonuc[market] = ty_oturum_sagla()
        elif market == "hb":
            sonuc[market] = hb_oturum_sagla()
        elif market == "id":
            sonuc[market] = id_oturum_sagla()
        elif market == "n11":
            sonuc[market] = n11_oturum_sagla()
        elif market == "paz":
            sonuc[market] = paz_oturum_sagla()
        elif market == "ptt":
            sonuc[market] = ptt_oturum_sagla()
        elif market == "koc":
            sonuc[market] = koc_oturum_sagla()
        else:
            sonuc[market] = oturum_sagla(market)
        if sonuc[market] not in ("zaten_acik", "giris_yapildi"):
            print(f"[bekci] {market}: {sonuc[market]}", flush=True)
        elif sonuc[market] == "giris_yapildi":
            print(f"[bekci] {market}: OTOMATİK GİRİŞ yapıldı ✓", flush=True)
        if sonuc[market] != _GIRIS_SURUYOR:
            _bekleme_yaz(market, sonuc[market])
    return sonuc


_CDP_HATA = {"n": 0, "son_restart": 0.0}


def _cdp_selfheal(sonuc: dict) -> None:

    if not sonuc:
        return


    bakilan = [str(v) for k, v in sonuc.items() if not (k == "ptt" and v == "sifre_yok")]
    kotu = bool(bakilan) and all(v.startswith(("cdp_yok", "hata:BrowserType.connect_over_cdp")) for v in bakilan)
    if not kotu:
        _CDP_HATA["n"] = 0
        return
    _CDP_HATA["n"] += 1
    if _CDP_HATA["n"] < 3 or time.time() - _CDP_HATA["son_restart"] < 600:
        return
    _CDP_HATA["n"] = 0
    _CDP_HATA["son_restart"] = time.time()
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" "
                        "| Where-Object { $_.CommandLine.Contains($env:KOKPIT_MANAGED_PROFILE) } "
                        "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       env=dict(os.environ, KOKPIT_MANAGED_PROFILE="--user-data-dir=" + PROFIL), timeout=120, capture_output=True)
        print("[bekci] CDP kilitliydi — panel Chrome sıfırlandı", flush=True)
        olay_yaz("chrome", "sifirlandi", mesaj="üst üste 3 tur Chrome'a bağlanılamadı — bekçi Chrome'u kapattı (yeniden açılacak)")
        time.sleep(8)
    except Exception as e:
        _sessiz(e)


def _tur_bekleme_sn(sonuc: dict | None, aralik_sn: int) -> int:

    try:
        if any(_sonuc_sinifi(v) == "altyapi" for v in (sonuc or {}).values()):
            return int(OTO_KURAL["altyapi_bekle_sn"])
    except Exception as e:
        _sessiz(e)
    return aralik_sn


def bekci_dongusu(aralik_sn: int = 300):

    print("[bekci] oturum bekçisi başladı (5 dk döngü; altyapı hatasında 2 dk)", flush=True)
    while True:
        bekle = aralik_sn
        try:
            sonuc = hepsini_sagla()
            _cdp_selfheal(sonuc)
            bekle = _tur_bekleme_sn(sonuc, aralik_sn)
        except Exception as e:
            print(f"[bekci] döngü hatası: {e}", flush=True)
        if _UYANDIR.wait(bekle):
            _UYANDIR.clear()
            print("[bekci] nabız uyandırdı — tur öne alındı", flush=True)
            time.sleep(2)


def bekci_baslat():
    import threading
    _bayat_bekleyen_temizle()
    t = threading.Thread(target=bekci_dongusu, daemon=True, name="oturum-bekcisi")
    t.start()
    if os.environ.get("KOKPIT_NABIZ") != "0":
        threading.Thread(target=nabiz_dongusu, daemon=True, name="oturum-nabzi").start()
    return t
