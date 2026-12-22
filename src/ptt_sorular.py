from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

BFF = "https://merchant-bff.pttavm.com/api/v1/qna"
CEVAP_ENCOK = 2000
CEVAP_ENAZ = 10
_BEKLEYEN_LIMIT = 50
_YANITLANAN_LIMIT = 20
_TTL = 60
_HATA_TTL = 120
_BAYAT_AZAMI = 600
_CACHE: dict = {"z": 0.0, "v": None, "hz": 0.0, "hata": None, "zorla": False}
_SON_CEVAP: dict = {}
_SON_CEVAP_SN = 900
_KILIT = threading.Lock()


def _istek_js(istekler: list) -> str:


    return """(async () => {
      const istekler = %s;
      const BFF = 'https://merchant-bff.pttavm.com/api/v1';
      const cerez = ad => { const c = document.cookie.split('; ').find(x => x.startsWith(ad + '='));
                            return c ? decodeURIComponent(c.split('=')[1]) : ''; };
      const yaz = (ad, deger, bitis) => {
        let r = encodeURIComponent(ad) + '=' + encodeURIComponent(deger);
        if (bitis) { const d = typeof bitis === 'number' ? new Date(Date.now() + bitis * 1e3) : new Date(bitis);
                     r += '; expires=' + d.toUTCString(); }
        document.cookie = r + '; domain=.pttavm.com; path=/; secure; samesite=strict'; };
      const sil = ad => { document.cookie = encodeURIComponent(ad) + '=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT'; };
      let csrf = '';
      const csrfAl = async () => { try { const r = await fetch(BFF + '/csrf-token', {credentials: 'include',
          headers: {'Accept': 'application/json'}}); const j = await r.json();
          csrf = (j && j.data && j.data.csrf_token) || ''; } catch (e) { csrf = ''; } };
      let yenilendi = '';
      const yenile = async () => {
        const r = await fetch(BFF + '/auth/refresh', {method: 'POST', credentials: 'include',
          headers: {'Accept': 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
          body: '{}'});
        let j = null; try { j = await r.json(); } catch (e) {}
        if (!(r.ok && j && j.success && j.data && j.data.accessToken)) { yenilendi = 'basarisiz:' + r.status; return false; }
        const t = j.data;
        sil('accessToken'); sil('refreshToken');
        yaz('accessToken', t.accessToken, t.accessTokenExpiresAt);
        yaz('refreshToken', t.refreshToken, t.refreshTokenExpiresAt);
        yaz('loggedIn', '', t.refreshTokenExpiresAt);
        yenilendi = 'ok'; return true; };
      await csrfAl();
      if (!cerez('accessToken')) await yenile();
      const gonder = r0 => {
        const H = {'Accept': 'application/json', 'Content-Type': 'application/json'};
        const tok = cerez('accessToken'); if (tok) H['Authorization'] = 'Bearer ' + tok;
        if (csrf) H['X-CSRF-Token'] = csrf;
        return fetch(r0.u, {method: r0.m, credentials: 'include', headers: H,
                            body: r0.b == null ? undefined : JSON.stringify(r0.b)}); };
      const cikti = [];
      for (const r0 of istekler) {
        let r = await gonder(r0);
        if (r.status === 403) { await csrfAl(); r = await gonder(r0); }
        else if (r.status === 401 && yenilendi !== 'ok' && await yenile()) r = await gonder(r0);
        const tani = 'url=' + location.pathname + ' token=' + (cerez('accessToken') ? 'var' : 'yok')
          + ' yenileme=' + (yenilendi || '-') + ' csrf=' + (csrf ? 'var' : 'yok');
        cikti.push({s: r.status, b: await r.text(), t: tani});
        if (r.status === 401) break;
      }
      return JSON.stringify(cikti);
    })()""" % json.dumps(istekler, ensure_ascii=False)


def yokla_ifadesi() -> str:

    return _istek_js([{"m": "GET", "u": f"{BFF}/questions/unanswered-count", "b": None}])


def yoklama_sonucu(ham) -> bool | None:

    try:
        d = (json.loads(ham) if isinstance(ham, str) else ham or [{}])[0]
    except Exception:
        return None
    if d.get("s") == 200:
        return True
    if d.get("s") == 401:
        return False
    return None

def _panel_istek(istekler: list, zaman_asimi: float = 45) -> list:

    import asyncio as _aio
    import urllib.request as _ur
    import websockets as _ws
    try:
        hedefler = json.loads(_ur.urlopen("http://127.0.0.1:9222/json/list", timeout=6).read())
    except Exception as e:
        raise RuntimeError(f"CDP /json/list yok: {e}")
    h = next((x for x in hedefler if x.get("type") == "page"
              and "merchant.pttavm.com" in (x.get("url") or "")
              and "/magaza-giris" not in (x.get("url") or "")), None)
    if not h:
        raise RuntimeError("PTT AVM panel sekmesi yok ya da giriş sayfasında (merchant.pttavm.com) · sekmeler: "
                           + ", ".join(str(x.get("url") or "")[:60] for x in hedefler
                                       if "pttavm" in str(x.get("url") or ""))[:200])
    ifade = _istek_js(istekler)

    async def _calis():
        async with _ws.connect(h["webSocketDebuggerUrl"], open_timeout=8,
                               max_size=64 * 1024 * 1024) as ws:
            await ws.send(json.dumps(
                {"id": 1, "method": "Runtime.evaluate",
                 "params": {"expression": ifade, "awaitPromise": True,
                            "returnByValue": True}}))
            while True:
                c = json.loads(await _aio.wait_for(ws.recv(), timeout=zaman_asimi))
                if c.get("id") == 1:
                    sonuc = (c.get("result") or {}).get("result") or {}
                    if sonuc.get("type") == "string":
                        return json.loads(sonuc["value"])
                    istisna = ((c.get("result") or {})
                               .get("exceptionDetails") or {}).get("text")
                    raise RuntimeError(f"PTT sorular sayfa js hatası: {istisna or sonuc}")
    if not _KILIT.acquire(timeout=8):
        raise RuntimeError("PTT sekmesi meşgul (başka okuma sürüyor)")
    try:
        return _aio.run(_calis())
    finally:
        _KILIT.release()


def _govde(d) -> dict:
    kod = (d or {}).get("s")
    if kod == 401:
        raise RuntimeError("PTT AVM panel oturumu düşmüş (401) · " + str((d or {}).get("t") or "")[:200])
    if kod != 200:
        raise RuntimeError(f"PTT sorular HTTP {kod}: " + str((d or {}).get("b") or "")[:160])
    try:
        v = json.loads((d or {}).get("b") or "")
    except Exception:
        raise RuntimeError("PTT sorular yanıtı JSON değil")
    if not isinstance(v, dict) or v.get("success") is False:
        raise RuntimeError("PTT sorular yanıtı başarısız: "
                           + str(((v or {}).get("error") or {}).get("detail") or "")[:120])
    return v


def _ms(t) -> int:
    if not t:
        return 0
    try:
        return int(datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return 0


def _duz(html) -> str:

    t = re.sub(r"<br\s*/?>|</p>", "\n", str(html or ""), flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'")):
        t = t.replace(a, b)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _mesaj_metni(m: dict) -> str:
    return _duz(m.get("context") or m.get("text") or m.get("content") or "")


def _kimlik(x: dict) -> str:

    return str(x.get("id") or x.get("questionId") or "")


def _satir(x: dict, detay: dict | None, yanitli: bool) -> dict:

    d = detay or {}
    urun = d.get("product") or x.get("product") or {}
    musteri = d.get("customer") or x.get("customer") or {}
    son = x.get("lastMessage") or {}
    mesajlar = []
    for m in (d.get("messages") or []):
        if not isinstance(m, dict):
            continue
        tip = str(m.get("senderType") or "")
        mesajlar.append({"kim": "musteri" if tip == "Customer" else ("biz" if tip == "Merchant" else "sistem"),
                         "metin": _mesaj_metni(m),
                         "tarih": _ms(m.get("createdAt") or m.get("date")),
                         "durum": m.get("status"),
                         "redNeden": m.get("rejectReasonDescription") or ""})
    if not mesajlar and son:
        mesajlar.append({"kim": "musteri" if son.get("senderType") == "Customer" else "biz",
                         "metin": _duz(son.get("text")), "tarih": _ms(x.get("createdAt"))})


    son_m = max((i for i, m in enumerate(mesajlar) if m["kim"] == "musteri"), default=-1)
    soru = mesajlar[son_m]["metin"] if son_m >= 0 else ""
    cevaplar = [m for m in mesajlar[son_m + 1:] if m["kim"] == "biz"]
    tarih = (mesajlar[son_m]["tarih"] if son_m >= 0 and mesajlar[son_m].get("tarih")
             else _ms(x.get("createdAt") or d.get("createdAt")))
    if detay and d.get("isAnswered") is not None:
        yanitlandi = bool(d.get("isAnswered"))
    else:
        yanitlandi = yanitli
    return {

        "id": str(d.get("questionId") or x.get("questionId") or _kimlik(x)),
        "konusmaId": _kimlik(x), "pz": "ptt",
        "soru": soru, "cevap": (cevaplar[-1]["metin"] if cevaplar else ""),
        "cevapDurum": (cevaplar[-1].get("durum") if cevaplar else None),
        "soruImg": None, "mesajlar": mesajlar,
        "urun": urun.get("name") or "", "kod": str(urun.get("id") or ""), "barkod": "",
        "img": urun.get("imgUrl") if str(urun.get("imgUrl") or "").startswith("http") else None,
        "soran": str(musteri.get("name") or ""),
        "platform": "PTT AVM",
        "durum": "yanıtlandı" if yanitlandi else "bekliyor",
        "cevaplanabilir": d.get("isAnswerable") if detay else None,
        "tarih": tarih,
        "cevapTarih": (cevaplar[-1]["tarih"] if cevaplar else 0),
    }


def _liste_adresi(cevapli: bool, limit: int) -> str:
    return (f"{BFF}/conversations?offset=0&limit={int(limit)}&isAnswered={'true' if cevapli else 'false'}"
            "&sortBy=lastMessageDate&sortDirection=desc")


def ptt_sorular_cek(force: bool = False) -> dict:

    simdi = time.time()
    if not (force or _CACHE.get("zorla")):
        if _CACHE["v"] and simdi - _CACHE["z"] < _TTL:
            return _CACHE["v"]
        if _CACHE["hata"] and simdi - _CACHE["hz"] < _HATA_TTL:
            return _hata_yaniti(simdi)
    try:
        ilk = _panel_istek([{"m": "GET", "u": _liste_adresi(False, _BEKLEYEN_LIMIT), "b": None},
                            {"m": "GET", "u": _liste_adresi(True, _YANITLANAN_LIMIT), "b": None}])
        if ilk and (ilk[0] or {}).get("s") == 401:
            _govde(ilk[0])
        if len(ilk) < 2:
            raise RuntimeError("PTT sorular: eksik yanıt")
        bek_v, yan_v = _govde(ilk[0]), _govde(ilk[1])
        bek = [x for x in (bek_v.get("data") or []) if isinstance(x, dict) and _kimlik(x)]
        yan = [x for x in (yan_v.get("data") or []) if isinstance(x, dict) and _kimlik(x)]

        detay_al = bek + yan
        detaylar: dict = {}
        if detay_al:
            try:
                yan_d = _panel_istek([{"m": "GET", "u": f"{BFF}/conversations/{_kimlik(x)}", "b": None}
                                      for x in detay_al], zaman_asimi=90)
                for x, d in zip(detay_al, yan_d):
                    try:
                        detaylar[_kimlik(x)] = _govde(d).get("data") or {}
                    except Exception as _sh:
                        _sessiz(_sh)
            except Exception as e:
                print(f"[ptt-soru] detay okunamadı: {e}", flush=True)
        sorular, gorulen = [], set()
        for x, yanitli in [(x, False) for x in bek] + [(x, True) for x in yan]:
            k = _kimlik(x)
            if k in gorulen:
                continue
            gorulen.add(k)
            sorular.append(_satir(x, detaylar.get(k), yanitli))
        bek_top = int(((bek_v.get("pagination") or {}).get("totalCount")) or len(bek))
        yan_top = int(((yan_v.get("pagination") or {}).get("totalCount")) or len(yan))
        sayac = {"bekleyen": bek_top, "yanitlanan": yan_top, "toplam": bek_top + yan_top}
    except Exception as e:
        _CACHE.update(hz=simdi, hata=str(e)[:200], zorla=False)
        if "(401)" in str(e) and "yenileme=basarisiz" in str(e):
            _bekciyi_uyandir("soru okumasında panel token'ı yenilenemedi (401)")
        return _hata_yaniti(simdi)
    veri = _son_cevap_uygula({"status": "ok", "sayac": sayac, "sorular": sorular,
                              "guncellendi": time.strftime("%d.%m %H:%M")})
    _CACHE.update(z=simdi, v=veri, hz=0.0, hata=None, zorla=False)
    return veri


def _bekciyi_uyandir(neden: str) -> None:

    try:
        from src import oturum_bekcisi as _ob
        if _ob._dustu_isaretle("ptt", neden):
            _ob.olay_yaz("ptt", "dustu", mesaj=neden)
            _ob._UYANDIR.set()
    except Exception as _sh:
        _sessiz(_sh)


def _hata_yaniti(simdi: float) -> dict:
    hata = _CACHE.get("hata") or "PTT AVM soruları okunamadı"
    son = _CACHE.get("v")
    if son and simdi - _CACHE["z"] < _BAYAT_AZAMI:
        return {**son, "bayat": True, "hata": hata}
    return {"status": "err", "hata": hata, "sayac": {}, "sorular": []}


def _son_cevap_uygula(veri: dict) -> dict:

    simdi = time.time()
    for sid in [k for k, v in list(_SON_CEVAP.items()) if simdi - v["z"] > _SON_CEVAP_SN]:
        _SON_CEVAP.pop(sid, None)
    if not _SON_CEVAP:
        return veri
    sorular = []
    for s in veri.get("sorular") or []:
        k = _SON_CEVAP.get(str(s.get("id")))
        if k and s.get("durum") == "bekliyor":
            ms = int(k["z"] * 1000)
            s = {**s, "durum": "yanıtlandı", "cevap": k["cevap"], "cevapTarih": ms, "yerel": True,
                 "cevapDurum": "Pending",
                 "mesajlar": list(s.get("mesajlar") or []) + [{"kim": "biz", "metin": k["cevap"], "tarih": ms}]}
        sorular.append(s)
    return {**veri, "sorular": sorular}


def soru_bekleyen_onbellek() -> int:

    son = _CACHE.get("v") or {}
    if not son or time.time() - _CACHE["z"] > _BAYAT_AZAMI:
        return 0
    return int((son.get("sayac") or {}).get("bekleyen") or 0)


def ptt_soru_cevapla(soru_id: str, cevap_metin: str) -> dict:

    sid = str(soru_id or "").strip()
    metin = str(cevap_metin or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", sid):
        return {"status": "err", "hata": "geçersiz soru kimliği"}
    if not (CEVAP_ENAZ <= len(metin) <= CEVAP_ENCOK):
        return {"status": "err", "hata": f"PTT cevabı {CEVAP_ENAZ}–{CEVAP_ENCOK} karakter olmalı "
                                         f"(şu an {len(metin)})"}
    try:
        d = (_panel_istek([{"m": "POST", "u": f"{BFF}/questions/{sid}/answer", "b": {"text": metin}}])
             or [{}])[0]
    except Exception as e:
        ileti = str(e)
        if "sekmesi yok" in ileti or "/json/list yok" in ileti or "meşgul" in ileti:
            return {"status": "err", "hata": f"cevap gönderilemedi: {ileti[:160]}"}
        return {"status": "belirsiz", "hata": "cevabın gidip gitmediği bilinmiyor — PTT AVM panelinden "
                                              f"kontrol edin ({ileti[:120]})"}
    kod = d.get("s")
    try:
        g = json.loads(d.get("b") or "{}")
    except Exception:
        g = {}
    if kod in (200, 201, 204) and not (isinstance(g, dict) and g.get("success") is False):
        _SON_CEVAP[sid] = {"z": time.time(), "cevap": metin}
        if _CACHE.get("v"):
            _CACHE["v"] = _son_cevap_uygula(_CACHE["v"])
        _CACHE["zorla"] = True
        return {"status": "ok", "mesaj": "Cevap gönderildi (PTT incelemesinden sonra yayına girer)"}
    if kod == 401:
        return {"status": "err", "hata": "PTT AVM panel oturumu düşmüş — cevap gönderilmedi"}
    ayrinti = ""
    if isinstance(g, dict):
        ayrinti = str((g.get("error") or {}).get("detail") or g.get("message") or "")
    return {"status": "err", "hata": f"PTT cevabı reddetti (HTTP {kod})"
                                     + (f": {ayrinti[:160]}" if ayrinti else "")}
