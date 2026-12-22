from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit


_CDP = "http://127.0.0.1:9222"
_KOK = "https://so.n11.com"
_LISTE_YOL = "/selleroffice/checkout/productCheckoutCampaignManagementView"
_FORM_YOL = "/selleroffice/checkout/productCheckoutCampaignView"
_KAYDET_ID = "btnSave"
_BOS_METIN = "Bu kriterlerde bir kayıt bulunmamaktadır."
_KOLONLAR = (
    "Kampanya Kodu", "Kampanya Adı", "Kampanya Koşulu", "Başlangıç", "Bitiş",
    "Oluşturma Tarihi", "Son Değiştirme Tarihi",
)
_SECENEKLER = (
    ("campaignType", "0", "Minimum Sepet Tutarı", "campaignTypeAmount"),
    ("campaignType", "1", "Minimum Ürün Adedi", "campaignTypeRatio"),
    ("bundleDiscountType", "0", "Sepette Fiyat İndirimi", "discountTypeAmount"),
    ("bundleDiscountType", "1", "Sepette Yüzde İndirimi", "discountTypeRatio"),
)


_LISTE_DURUMU = r"""
(ayar) => {
  const duzelt = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const gorunur = (el) => el.getClientRects().length > 0 &&
    getComputedStyle(el).visibility === 'visible';
  const kapsayici = document.getElementById('checkoutDataTable');
  const govde = document.getElementById('checkoutDataTable_data');
  if (!kapsayici || !govde || !kapsayici.contains(govde) || !gorunur(govde)) return false;

  const basliklar = Array.from(kapsayici.querySelectorAll('thead')).filter(gorunur)
    .map((thead) => Array.from(thead.querySelectorAll('th'))
      .map((th) => duzelt(th.innerText)))
    .filter((kolonlar) => ayar.kolonlar.every((kolon) => kolonlar.includes(kolon)));
  if (!basliklar.length || basliklar.some((kolonlar) =>
      kolonlar.join('|') !== basliklar[0].join('|'))) return false;
  const kolonlar = basliklar[0];
  if (ayar.once) {
    const iz = { govde, degisti: false };
    new MutationObserver(() => { iz.degisti = true; }).observe(govde, {
      childList: true, characterData: true, subtree: true,
    });
    window.__kokpitN11SepetArama = iz;
    return performance.timeOrigin;
  }
  const iz = window.__kokpitN11SepetArama;
  if (performance.timeOrigin === ayar.oncekiBelge &&
      (!iz || (govde === iz.govde && !iz.degisti))) return false;
  const satirlar = Array.from(govde.rows).filter(gorunur);
  if (satirlar.length === 1 && satirlar[0].cells.length === 1 &&
      duzelt(satirlar[0].innerText) === ayar.bosMetin) {
    return { durum: 'bos', mevcut: [], gorunenKayitAdedi: 0 };
  }
  if (!satirlar.length) return false;
  const mevcut = [];
  for (const satir of satirlar) {
    if (satir.cells.length !== kolonlar.length) continue;
    const kayit = Object.fromEntries(ayar.kolonlar.map((alan) =>
      [alan, duzelt(satir.cells[kolonlar.indexOf(alan)]?.innerText)]));
    if (kayit['Kampanya Kodu']) mevcut.push(kayit);
  }
  return { durum: 'kayit_var', mevcut, gorunenKayitAdedi: satirlar.length };
}
"""


class _PanelDogrulamaHatasi(RuntimeError):
    pass


def _n11_ekrani_mi(url, yol):
    adres = urlsplit(url)
    return adres.scheme == "https" and adres.netloc == "so.n11.com" and adres.path in (
        yol, yol + ".xhtml",
    )


@contextmanager
def _gecici_sekme(cdp_url, timeout_ms):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        tarayici = playwright.chromium.connect_over_cdp(cdp_url, timeout=timeout_ms)
        if not tarayici.contexts:
            raise _PanelDogrulamaHatasi("N11 oturumunun bulunduğu tarayıcı bağlamı yok.")
        sayfa = tarayici.contexts[0].new_page()
        sayfa.set_default_timeout(timeout_ms)
        try:
            yield sayfa
        finally:
            if not sayfa.is_closed():
                sayfa.close()


def _listeyi_ac(sayfa):
    sayfa.goto(_KOK + _LISTE_YOL, wait_until="domcontentloaded")
    if not _n11_ekrani_mi(sayfa.url, _LISTE_YOL):
        raise _PanelDogrulamaHatasi("N11 Sepette Ek İndirim Listesi açılmadı. Panel oturumunu kontrol edin.")
    for metin in ("Sepette Ek İndirim Listesi", "Kampanya Arama", "Kampanya Listesi"):
        sayfa.get_by_text(metin, exact=True).first.wait_for(state="visible")


def _arama_istegi_mi(istek, yol, kaynak, *, filtresiz=False):
    if istek.method != "POST" or not _n11_ekrani_mi(istek.url, yol):
        return False
    try:
        alanlar = parse_qs(istek.post_data or "", keep_blank_values=True, max_num_fields=512)
    except ValueError:
        return False
    jsf_kaynagi = alanlar.get("javax.faces.source", alanlar.get("jakarta.faces.source"))
    if jsf_kaynagi != [kaynak]:
        return False
    if not filtresiz:
        return True
    return (
        all(alanlar.get(kimlik) == [""] for kimlik in (
            "bundleNameCriteria", "startDate_input", "endDate_input",
        ))
        and alanlar.get("slctDateType_input") == ["CREATE_DATE"]
    )


def _ajax_tamamla(sayfa, hedef, yol, kaynak, *, filtresiz=False):
    with sayfa.expect_request_finished(
        lambda istek: _arama_istegi_mi(istek, yol, kaynak, filtresiz=filtresiz)
    ) as biten:
        hedef.click()
    yanit = biten.value.response()
    if yanit is None or not yanit.ok:
        raise _PanelDogrulamaHatasi("N11 paneli işlemi başarıyla yanıtlamadı.")


def _arama_filtresini_dogrula(sayfa):
    bos_alanlar = ("bundleNameCriteria", "startDate_input", "endDate_input")
    if any(sayfa.locator(f"#{alan}").input_value() != "" for alan in bos_alanlar):
        raise _PanelDogrulamaHatasi("N11 kampanya adı veya tarih filtresi dolu. Tam liste doğrulanmadı.")
    if sayfa.locator("#slctDateType_input").input_value() != "CREATE_DATE":
        raise _PanelDogrulamaHatasi("N11 kampanya tarih filtresinin varsayılanı doğrulanmadı.")


def mevcut_indirimleri_oku(cdp_url=_CDP, *, timeout_ms=20000):

    durum = {
        "kapsamDogrulandi": False, "durum": "dogrulanamadi", "urunIdleri": None,
        "gorunenKayitAdedi": None, "mevcut": [], "hata": None,
    }
    try:
        with _gecici_sekme(cdp_url, timeout_ms) as sayfa:
            _listeyi_ac(sayfa)
            _arama_filtresini_dogrula(sayfa)
            ara = sayfa.get_by_role("button", name="Ara", exact=True)
            kaynak = ara.get_attribute("id")
            if not kaynak:
                raise _PanelDogrulamaHatasi("N11 Ara düğmesi doğrulanamadı.")
            ayar = {"kolonlar": list(_KOLONLAR), "bosMetin": _BOS_METIN}
            once = sayfa.wait_for_function(_LISTE_DURUMU, arg={**ayar, "once": True})
            try:
                belge = once.json_value()
            finally:
                once.dispose()
            _ajax_tamamla(sayfa, ara, _LISTE_YOL, kaynak, filtresiz=True)
            guncel = sayfa.wait_for_function(_LISTE_DURUMU, arg={**ayar, "oncekiBelge": belge})
            try:
                sonuc = guncel.json_value()
            finally:
                guncel.dispose()
            if not _n11_ekrani_mi(sayfa.url, _LISTE_YOL):
                raise _PanelDogrulamaHatasi("N11 araması liste ekranında sonuçlanmadı.")
        durum.update(sonuc)
        if sonuc["durum"] == "bos":
            durum.update(kapsamDogrulandi=True, urunIdleri=[])
        else:
            durum["hata"] = "N11 listesinde kayıt var. Kampanyaların tüm ürün kapsamı doğrulanmadı."
    except _PanelDogrulamaHatasi as hata:
        durum["hata"] = str(hata)
    except Exception as hata:
        durum["hata"] = f"N11 mağaza kampanyaları doğrulanamadı ({type(hata).__name__})."
    return durum


def _sayisal_alan_var(sayfa, alan):
    kok = f'[id="{alan}"]'
    giris = 'input:is([type="number"], [type="text"], :not([type])):visible'
    girisler = sayfa.locator(f"{giris}{kok}, {kok} {giris}")
    return any(giris.is_editable() for giris in girisler.all())


def indirim_formunu_kontrol_et(cdp_url=_CDP, *, timeout_ms=20000):

    durum = {
        "formAcildi": False, "alanlar": {secenek[3]: False for secenek in _SECENEKLER},
        "kontrolEdilenAlanlar": [], "kaydetGorunur": False, "yazmaHazir": False, "hata": None,
    }
    try:
        with _gecici_sekme(cdp_url, timeout_ms) as sayfa:
            _listeyi_ac(sayfa)
            sayfa.get_by_role("button", name="Sepette İndirim Oluştur", exact=True).click()
            sayfa.wait_for_url(lambda url: _n11_ekrani_mi(url, _FORM_YOL))
            sayfa.locator("#txtBundleName").wait_for(state="visible")
            sayfa.locator("#budgetLimit").wait_for(state="visible")
            durum["formAcildi"] = True
            kaydet = sayfa.get_by_role("button", name="Kaydet", exact=True).and_(
                sayfa.locator(f"#{_KAYDET_ID}")
            )
            durum["kaydetGorunur"] = kaydet.is_visible()
            for kaynak, sira, _, alan in _SECENEKLER:
                radio_kimligi = f"{kaynak}:{sira}"
                if not sayfa.locator(f'[id="{radio_kimligi}"]').is_checked():
                    hedef = sayfa.locator(
                        f'.ui-radiobutton:has(input[id="{radio_kimligi}"]) .ui-radiobutton-box'
                    )
                    _ajax_tamamla(sayfa, hedef, _FORM_YOL, kaynak)
                    sayfa.wait_for_function(
                        """(id) => {
                          const kuyruk = window.PrimeFaces?.ajax?.Queue;
                          return document.getElementById(id)?.checked &&
                            (!kuyruk || kuyruk.isEmpty());
                        }""",
                        arg=radio_kimligi,
                    ).dispose()
                durum["alanlar"][alan] = _sayisal_alan_var(sayfa, alan)
                durum["kontrolEdilenAlanlar"].append(alan)
        eksikler = [etiket for _, _, etiket, alan in _SECENEKLER if not durum["alanlar"][alan]]
        if eksikler:
            durum["hata"] = "N11 formunda şu seçeneklerin değer alanları eksik. " + " · ".join(eksikler)
        elif not durum["kaydetGorunur"]:
            durum["hata"] = "N11 Kaydet düğmesi bulunamadı."
        else:
            durum["hata"] = "Kaydet ve sayısal alanlar göründü. Kaydın sonucu henüz doğrulanmadı."
    except _PanelDogrulamaHatasi as hata:
        durum["hata"] = str(hata)
    except Exception as hata:
        durum["hata"] = f"N11 kampanya formu doğrulanamadı ({type(hata).__name__})."
    return durum
