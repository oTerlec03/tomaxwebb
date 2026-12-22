from __future__ import annotations

import re
import time

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ONEK = "Kampanyaya ürün eklerken sorun oluştu"
GECICI_BEKLEME = (3, 8, 20)
AZAMI_CAKISMA_TUR = 2

SINIFLAR = ("sku_cakisma", "kampanya_katili", "fiyat_ust", "gecici", "oturum", "bilinmeyen")
_YANIT_ADI = {"sku_cakisma": "cakisma"}

_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ç": "c", "ç": "c",
                     "Ğ": "g", "ğ": "g", "Ö": "o", "ö": "o", "Ü": "u", "ü": "u"})
_ONEK_RE = re.compile(r"^\s*Kampanyaya\s+[uü]r[uü]n\s+eklerken\s+sorun\s+olu[sş]tu\s*[—–\-:.]*\s*", re.IGNORECASE)
_SKU_RE = re.compile(r"\bSKU\s+([A-Za-z0-9_\-]{2,})", re.IGNORECASE)
_SKU_DEGIL = {"icin", "için", "ile", "ve", "bir", "zaten", "yok", "hatali"}


def _norm(s) -> str:

    return str(s or "").translate(_TR).lower()


def detay(mesaj) -> str:

    return _ONEK_RE.sub("", str(mesaj or ""), count=1).strip()


def _durum_kodu(status):
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def siniflandir(mesaj, status=None) -> str:

    st = _durum_kodu(status)
    d = _norm(detay(mesaj))
    tam = _norm(mesaj)
    if "zaten bir sepet kampanyasina" in d:
        return "sku_cakisma"
    if re.search(r"zaten\s+katil(?:inmis|indi|din|mis|dik)", d):
        return "kampanya_katili"
    if "daha yuksek olamaz" in d:
        return "fiyat_ust"
    if st in (401, 403) or re.search(
            r"oturum|hb duraklatildi|hb auth|login gerekir|unauthorized|forbidden", tam):
        return "oturum"
    if (st in (429, 502, 503, 504) or "opensearch" in tam or "open search" in tam
            or re.search(r"service unavailable|bad gateway|gateway time|too many requests|zaman asimi|timed? ?out|"
                         r"readtimeout|connecttimeout|writetimeout|pooltimeout|connecterror|readerror|remoteprotocolerror|"
                         r"connection (?:reset|refused|aborted|error)|temporarily unavailable|\b(?:429|502|503|504)\b", tam)):
        return "gecici"
    return "bilinmeyen"


def yanit_sinifi(sinif) -> str | None:

    if not sinif:
        return None
    return _YANIT_ADI.get(sinif, sinif)


def sku_ayikla(mesaj) -> list:

    bulunan = []
    for s in _SKU_RE.findall(str(mesaj or "")):
        if _norm(s) in _SKU_DEGIL or s in bulunan:
            continue
        bulunan.append(s)
    return bulunan


class HBSepetHatasi(RuntimeError):


    def __init__(self, mesaj, status=None, ham="", sinif=None):
        super().__init__(mesaj)
        self.mesaj = str(mesaj)
        self.status = status
        self.ham = str(ham or "")[:300]
        self.sinif = sinif or siniflandir(self.mesaj, status)


def hata_sinifi(e) -> str:

    s = getattr(e, "sinif", None)
    if s in SINIFLAR:
        return s
    return siniflandir(str(e), getattr(e, "status", None))


def cakisma_metni(cakisan: dict, ch: dict | None = None, azami: int = 2) -> str:

    if not cakisan:
        return "Ürünler şu an başka bir sepet kampanyasında; HB bir ürünü aynı anda yalnız bir sepet kampanyasında tutar."
    parcalar = []
    for sku, ad in list((cakisan or {}).items())[:azami]:
        etiket = (ch or {}).get(sku) or sku
        hedef = f"{ad} kampanyasında" if ad else "başka bir sepet kampanyasında"
        parcalar.append(f"{etiket} şu an {hedef}")
    ek = len(cakisan or {}) - azami
    govde = "; ".join(parcalar) + (f" ve {ek} ürün daha" if ek > 0 else "")
    return govde + "; HB bir ürünü aynı anda yalnız bir sepet kampanyasında tutar."


def tr_mesaj(sinif, ctx: dict | None = None) -> str:

    ctx = ctx or {}
    s = {"cakisma": "sku_cakisma"}.get(sinif, sinif)
    if s == "sku_cakisma":
        cakisan = ctx.get("cakisan")
        if not cakisan and (ctx.get("urun") or ctx.get("kampanya")):
            cakisan = {str(ctx.get("urun") or "ürün"): ctx.get("kampanya") or ""}
        return cakisma_metni(cakisan or {"ürün": ""}, ctx.get("ch"))
    if s == "gecici":
        n = int(ctx.get("deneme") or 0)
        ham = _norm(ctx.get("ham"))
        if ham and "opensearch" not in ham and "open search" not in ham:
            kaynak = "HB servisi geçici olarak yanıt vermedi"
        else:
            kaynak = "HB arama servisi (OpenSearch) hata verdi"
        oto = f"{n} kez otomatik denendi, " if n else ""
        return (f"{kaynak} — bu Hepsiburada tarafında bir sorun; {oto}10 dk sonra tekrar deneyin. "
                "Ürün başka kampanyadaysa bu hata yine dönebilir.")
    if s == "kampanya_katili":
        return ("Bu kampanyaya zaten katıldınız. HB sepet kampanyasına katılım tek seferliktir; ürün eklemek için "
                "önce 'Kampanyadan çık' (tüm ürünler), sonra TAM ürün listesiyle yeniden katılın.")
    if s == "fiyat_ust":

        return ("Katılma fiyatı HB'nin izin verdiği üst sınırı (son 14 günlük fiyat) aşıyor; "
                "listeyi yenileyin, teklif sınır fiyatıyla gelir.")
    if s == "oturum":
        return "HB paneli oturumu düşmüş; elle yeniden giriş gerekiyor (otomasyonla giriş denenmez)."
    return "HB hatası: " + (str(ctx.get("ham") or "bilinmeyen hata")[:160])


def guvenli_apply(kid, butce, skular: dict, apply_fn, *, dogrula_fn=None, fiyat_sifa_fn=None, ad_fn=None,
                  gunluk_fn=None, uyku=None, gecici_bekleme=GECICI_BEKLEME, azami_cakisma_tur=AZAMI_CAKISMA_TUR) -> dict:

    skular = dict(skular or {})
    atlanan, atlanan_ad, notlar = [], {}, []
    deneme = cak_tur = gec_say = 0
    sifa_yapildi = gecici_gordu = False
    son = {"hata": None, "ham": "", "sinif": None}

    def _uyu(sn):
        (uyku or time.sleep)(sn)

    def _gunluk(**kw):
        if gunluk_fn is None:
            return
        try:
            gunluk_fn(dict(kw, kid=str(kid), sku=len(skular), deneme=deneme))
        except Exception as _sh:
            _sessiz(_sh)

    def _sonuc(ok, **kw):
        d = {"ok": ok, "yanit": None, "skular": dict(skular), "atlanan": list(atlanan), "atlananAd": dict(atlanan_ad),
             "deneme": deneme, "sinif": None, "hata": None, "mesaj": "", "ham": "", "tekrarDene": False,
             "notlar": list(notlar), "dogrulandi": False}
        d.update(kw)
        return d

    while True:
        if not skular:
            return _sonuc(False, sinif="cakisma", hata="Seçilen ürünlerin hepsi başka kampanyada "
                          "(HB katılıma izin vermiyor) — katılacak ürün kalmadı",
                          mesaj=cakisma_metni(atlanan_ad))
        deneme += 1
        try:
            y = apply_fn(kid, butce, dict(skular))
        except Exception as e:
            mesaj = str(e)
            st = getattr(e, "status", None)
            sinif = hata_sinifi(e)
            ham = str(getattr(e, "ham", "") or "")[:300]
            _gunluk(http=st, sinif=yanit_sinifi(sinif), mesaj=mesaj[:300], tip=type(e).__name__)
            son.update(hata=mesaj, ham=ham, sinif=sinif)
            if sinif == "kampanya_katili" and gecici_gordu:
                notlar.append("önceki (geçici hata veren) deneme HB'de uygulanmış — yeniden gönderme 'zaten katılınmış' "
                              "döndü, başarı sayıldı")
                return _sonuc(True, yanit="HB'de uygulanmış (önceki deneme)", dogrulandi=True)
            if sinif == "sku_cakisma" and cak_tur < azami_cakisma_tur:
                bozuk = [x for x in sku_ayikla(mesaj) if x in skular]
                if bozuk:
                    adlar = {}
                    if ad_fn is not None:
                        try:
                            adlar = ad_fn(list(bozuk)) or {}
                        except Exception as _sh:
                            _sessiz(_sh)
                    for x in bozuk:
                        skular.pop(x, None)
                        atlanan.append(x)
                        atlanan_ad[x] = adlar.get(x) or ""
                    cak_tur += 1
                    continue
            if sinif == "fiyat_ust" and not sifa_yapildi and fiyat_sifa_fn is not None:
                sifa_yapildi = True
                try:
                    r = fiyat_sifa_fn(kid, dict(skular), mesaj)
                except Exception as _sh:
                    _sessiz(_sh)
                    r = None
                if r:
                    skular, nt = dict(r[0]), r[1]
                    if nt:
                        notlar.append(nt)
                    continue
            if sinif == "gecici" and gec_say < len(gecici_bekleme):
                _uyu(gecici_bekleme[gec_say])
                gec_say += 1
                gecici_gordu = True
                bulunan = 0
                if dogrula_fn is not None:
                    try:
                        bulunan = int(dogrula_fn(kid, dict(skular)) or 0)
                    except Exception as _sh:
                        _sessiz(_sh)
                        bulunan = 0
                if bulunan:
                    notlar.append(f"HB geçici hata verdi ama katılım HB'de görünüyor ({bulunan} ürün) — yeniden gönderilmedi")
                    return _sonuc(True, yanit="HB'de uygulanmış (doğrulandı)", dogrulandi=True)
                continue
            ctx = {"ham": mesaj, "deneme": gec_say, "cakisan": dict(atlanan_ad) or None}
            return _sonuc(False, sinif=yanit_sinifi(sinif), hata=mesaj, ham=ham,
                          mesaj=tr_mesaj(sinif, ctx), tekrarDene=(sinif == "gecici"))
        else:
            _gunluk(http=200, sinif=None, mesaj=str(y)[:300])
            if atlanan:
                notlar.append(f"{len(atlanan)} ürün HB'de başka kampanyada çıktı — ayıklandı")
            return _sonuc(True, yanit=y)
