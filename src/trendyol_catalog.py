from __future__ import annotations

import json
import re
import sys
import time
import zipfile
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import httpx

CDP = "http://127.0.0.1:9222"
APIGW = "https://apigw.trendyol.com/partner/seller-product-bff-service"
VIDEO_BFF = "https://apigw.trendyol.com/partner/product-videocenter-sellersfxvideocontent-santral"
VIDEO_UPLOAD_BFF = "https://apigw.trendyol.com/product-videocenter-video-content-upload-bff-service"
TOKEN_JS = "document.cookie.match(/auth_token=([^;]+)/)?.[1] || ''"

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VIDEO_EXT = {".mp4", ".mov"}


COL_BARKOD = "Barkod"
COL_TSATIS = "Trendyol'da Satılacak Fiyat (KDV Dahil)"
COL_PIYASA = "Piyasa Satış Fiyatı (KDV Dahil)"
COL_STOK = "Ürün Stok Adedi"
COL_AD = "Ürün Adı"
COL_ACIKLAMA = "Ürün Açıklaması"
COL_GORSEL = [f"Görsel {i}" for i in range(1, 9)]


def _panel_page():
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    br = pw.chromium.connect_over_cdp(CDP)
    ctx = br.contexts[0]
    for pg in ctx.pages:
        if "partner.trendyol.com" in (pg.url or "") and "login" not in pg.url:
            return pw, br, pg
    br.close()
    pw.stop()
    raise RuntimeError("partner.trendyol.com sekmesi yok (Chrome CDP 9222, login olmalı)")


class Panel:


    def __init__(self, page):
        self.page = page
        self._refresh_token()

    def _refresh_token(self):
        self.token = self.page.evaluate(TOKEN_JS)
        if not self.token:
            print("auth_token yok — sayfa yenileniyor…")
            self.page.reload(wait_until="domcontentloaded")
            self.page.wait_for_timeout(6000)
            self.token = self.page.evaluate(TOKEN_JS)
        if not self.token:
            raise RuntimeError("auth_token alınamadı — panele login gerekli")

    def _headers(self):
        return {"authorization": f"Bearer {self.token}", "accept": "application/json"}

    def req(self, method: str, path: str, base: str = APIGW,
            body: dict | None = None, params: dict | None = None,
            raw: bytes | None = None) -> dict:
        r = self.page.evaluate(
            """async ([base, path, method, tok, body, params]) => {
                const qs = params ? '?' + new URLSearchParams(params).toString() : '';
                const opts = {method, headers: {authorization: 'Bearer ' + tok,
                                                accept: 'application/json'}};
                if (body !== null) {
                    opts.headers['Content-Type'] = 'application/json';
                    opts.body = JSON.stringify(body);
                }
                const r = await fetch(base + path + qs, opts);
                const t = await r.text();
                return {status: r.status, body: t};
            }""",
            [base, path, method, self.token, body, params],
        )
        if r["status"] == 401:
            self._refresh_token()
            return self.req(method, path, base, body, params)
        return r


    def counts(self) -> dict:
        return json.loads(self.req("GET", "/products/count")["body"])

    def list_products(self, barcode: str | None = None, page: int = 0,
                      size: int = 20) -> dict:
        params = {"page": page, "size": size, "approvalStatus": "APPROVED"}
        if barcode:
            params["barcode"] = barcode
        r = self.req("GET", "/products/listing-contents", params=params)
        return json.loads(r["body"])

    def exists(self, barcode: str) -> bool:
        r = self.req("GET", "/products/single-product/exists",
                     params={"barcode": barcode})
        return json.loads(r["body"]).get("exists", False)


    def gallery_search(self, name: str) -> list[dict]:
        r = self.req("GET", "/media-center/by-image-name",
                     params={"page": 0, "size": 10, "status": "VALID", "imageName": name})
        return json.loads(r["body"]).get("content", [])

    def gallery_presign(self, file_name: str) -> dict:
        r = self.req("GET", "/media-center/upload-url",
                     params={"locale": "tr", "checkExistence": "true",
                             "fileNames": file_name})
        return json.loads(r["body"])[0]

    def gallery_register(self, download_url: str, object_key: str,
                         name: str) -> dict:
        body = {"images": [{"url": download_url, "path": object_key, "name": name,
                            "resolution": "600x800", "dpi": 72}]}
        r = self.req("POST", "/media-center/upload-image", body=body)
        return {"status": r["status"], "body": r["body"][:300]}


    def video_list(self, state: str | None = None, page: int = 0,
                   size: int = 12) -> dict:
        params = {"title": "", "state": state or "", "page": page, "size": size,
                  "sortField": "CREATED_DATE", "orderDirection": "DESC",
                  "storeFrontId": 1, "culture": "tr-TR"}
        r = self.req("GET", "/video-contents", base=VIDEO_BFF, params=params)
        return json.loads(r["body"])

    def video_chips(self) -> list[dict]:
        r = self.req("GET", "/video-content-chips", base=VIDEO_BFF,
                     params={"storeFrontId": 1, "culture": "tr-TR"})
        return json.loads(r["body"])

    def video_products(self, barcode: str | None = None, page: int = 0,
                       size: int = 24) -> dict:

        params = {"listType": "all", "page": page, "size": size}
        if barcode:
            params["barcode"] = barcode
        r = self.req("GET", "/products", base=VIDEO_BFF, params=params)
        return json.loads(r["body"])

    def video_upload(self, video_path: str | Path) -> dict:

        import uuid
        video_path = Path(video_path)
        if video_path.suffix.lower() not in VIDEO_EXT:
            raise ValueError(f"Video uzantısı .mp4/.mov olmalı: {video_path.name}")
        files = {"videoFile": (video_path.name, video_path.read_bytes(),
                               "video/mp4")}
        with httpx.Client(timeout=600) as c:
            resp = c.post(f"{VIDEO_UPLOAD_BFF}/video-content-seller",
                          headers=self._headers(), files=files)
        return {"status": resp.status_code, "body": resp.text[:400]}

    def video_edit(self, video_id: str, body: dict) -> dict:

        r = self.req("PUT", "/video-content", base=VIDEO_BFF,
                     body={"id": video_id, **body})
        return {"status": r["status"], "body": r["body"][:400]}

    def video_thumbnail(self, video_id: str, image_path: str | Path) -> dict:

        image_path = Path(image_path)
        files = {"file": (image_path.name, image_path.read_bytes(), "image/jpeg")}
        with httpx.Client(timeout=120) as c:
            resp = c.post(f"{VIDEO_BFF}/video-content/{video_id}/thumbnail",
                          headers=self._headers(), files=files)
        return {"status": resp.status_code, "body": resp.text[:300]}

    def video_delete(self, video_id: str) -> dict:
        r = self.req("DELETE", f"/video-content/{video_id}", base=VIDEO_BFF)
        return {"status": r["status"], "body": r["body"][:200]}

    def video_status(self, video_id: str, status: str) -> dict:
        r = self.req("PUT", f"/video-content/{video_id}/status",
                     base=VIDEO_BFF, body={"status": status})
        return {"status": r["status"], "body": r["body"][:300]}


    def export_queue(self, barcode: str | None = None) -> dict:
        body: dict[str, Any] = {"approved": True}
        if barcode:
            body["barcode"] = barcode
        r = self.req("POST", "/products/export/queue", body=body)
        return {"status": r["status"], "body": r["body"][:300]}

    def export_history(self) -> list[dict]:
        r = self.req("GET", "/products/export/history")
        return json.loads(r["body"])

    def export_wait(self, t0_ms: int, timeout_s: int = 160) -> dict | None:

        deadline = time.time() + timeout_s
        while time.time() < deadline:
            time.sleep(4)
            for h in self.export_history():
                if (h.get("supplierExcelStatus") == "COMPLETED"
                        and h.get("url") and (h.get("time") or 0) >= t0_ms - 2000):
                    return h
        return None


def sanitize_name(name: str) -> str:

    name = re.sub(r"\s+", "_", name.strip())
    name = re.sub(r"[^A-Za-z0-9_\-]", "", name)
    return name[:39] or "gorsel"


def media_kind(path: str | Path) -> str:

    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    return ""


def media_upload(panel: Panel, path: str | Path, name: str = "") -> dict:

    path = Path(path)
    kind = media_kind(path)
    if kind == "image":
        url = gallery_upload(panel, path, name)
        return {"tur": "image", "url": url}
    if kind == "video":
        r = panel.video_upload(path)
        return {"tur": "video", "yanit": r}
    raise ValueError(f"Desteklenmeyen uzantı: {path.suffix} "
                     f"(görsel: {sorted(IMAGE_EXT)} · video: {sorted(VIDEO_EXT)})")


def gallery_upload(panel: Panel, image_path: str | Path, name: str) -> str:

    image_path = Path(image_path)
    name = sanitize_name(name or image_path.stem)
    if not name.lower().endswith(".png") and image_path.suffix:
        name += image_path.suffix.lower()
    presign = panel.gallery_presign(name)
    upload_url, download_url = presign["uploadUrl"], presign["downloadUrl"]
    from os import getenv
    object_key = presign.get("objectKey")
    if not object_key:
        seller_id = getenv("KOKPIT_TY_SELLER_ID", "")
        if not seller_id.isdigit() or f"/{seller_id}/" not in download_url:
            raise ValueError("Galeri nesne anahtarı doğrulanamadı")
        object_key = download_url.split(f"/{seller_id}/", 1)[-1]

    with httpx.Client(timeout=120) as c:
        resp = c.put(upload_url, content=image_path.read_bytes(),
                     headers={"Content-Type": "application/octet-stream"})
        resp.raise_for_status()
    reg = panel.gallery_register(download_url, object_key, name)
    if reg["status"] not in (200, 201):
        raise RuntimeError(f"Galeri kaydı hatası: {reg}")
    return download_url


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_trendyol_xlsx(path: str | Path) -> tuple[list[str], list[dict]]:

    z = zipfile.ZipFile(path)
    sheet = next(n for n in z.namelist()
                 if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
                 and "rels" not in n)
    headers: list[str] = []
    rows: list[dict] = []
    for _, elem in ET.iterparse(z.open(sheet), events=("end",)):
        if not elem.tag.endswith("}row"):
            continue
        cells: list[str] = []
        for c in elem.findall("m:c", _NS):
            v = c.find("m:v", _NS)
            is_ = c.find("m:is", _NS)
            if is_ is not None:
                cells.append("".join(x.text or "" for x in is_.findall("m:t", _NS)))
            elif v is not None:
                cells.append(v.text or "")
            else:
                cells.append("")
        if not any(cells):
            elem.clear()
            continue
        if not headers:
            headers = cells
        else:
            rows.append(dict(zip(headers, cells)))
        elem.clear()
    return headers, rows


def patch_in_place(src: str | Path, dst: str | Path,
                   edits: dict[str, dict[str, Any]]) -> int:

    import shutil
    src, dst = Path(src), Path(dst)
    with zipfile.ZipFile(src) as z:
        xml = z.read("xl/worksheets/sheet1.xml").decode("utf-8")


    m_head = re.search(r'<row r="1"[\s\S]*?</row>', xml)
    if not m_head:
        raise ValueError("Başlık satırı bulunamadı")
    head_cells = re.findall(
        r'<c r="([A-Z]+)1"[^>]*>(?:<is><t>([^<]*)</t></is>)?', m_head.group(0))
    col_of = {text: letter for letter, text in head_cells if text}
    if COL_BARKOD not in col_of:
        raise ValueError(f"'{COL_BARKOD}' kolonu yok — bu dosya Trendyol şablonu mu?")


    barkod_col = col_of[COL_BARKOD]
    patched = 0

    def patch_row(m: re.Match) -> str:
        nonlocal patched
        row_xml = m.group(0)
        row_no = m.group(1)
        bm = re.search(
            rf'<c r="{barkod_col}{row_no}"[^>]*><is><t>([^<]*)</t></is>', row_xml)
        if not bm or bm.group(1).strip() not in edits:
            return row_xml
        new_row = row_xml
        for kolon, deger in edits[bm.group(1).strip()].items():
            if kolon not in col_of:
                raise ValueError(f"Kolon yok: '{kolon}' — mevcut: {list(col_of)}")
            L = col_of[kolon]
            pat = (rf'<c r="{L}{row_no}"([^>]*)>(?:<is><t>[^<]*</t></is>|<v>[^<]*</v>)?'
                   rf'</c>')
            if not re.search(pat, new_row):
                raise ValueError(f"Hücre yok: {L}{row_no} ({kolon})")
            deger_xml = (str(deger).replace("&", "&amp;").replace("<", "&lt;")
                         .replace(">", "&gt;"))
            new_row = re.sub(
                pat,
                rf'<c r="{L}{row_no}"\1><is><t>{deger_xml}</t></is></c>',
                new_row, count=1)
        patched += 1
        return new_row

    xml = re.sub(r'<row r="(\d+)"[\s\S]*?</row>', patch_row, xml)


    import os
    hedef = dst
    if src.resolve() == dst.resolve():
        hedef = dst.with_suffix(dst.suffix + ".tmp")
    with zipfile.ZipFile(src) as zin, \
         zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = xml.encode("utf-8")
            zout.writestr(item, data)
    if hedef != dst:
        os.replace(hedef, dst)
    return patched


def import_xlsx(panel: Panel, path: str | Path, base_directory: str = "product-update",
                apply: bool = False) -> dict:

    path = Path(path)
    pre = panel.req("GET", "/products/import/pre-upload",
                    params={"fileName": path.name, "baseDirectory": base_directory,
                            "storageProvider": "OPENSTACK"})
    if pre["status"] != 200:
        return {"ok": False, "adim": "pre-upload", "yanit": pre["body"][:300]}
    presign = json.loads(pre["body"])
    plan = {
        "ok": True,
        "pre_upload": presign,
        "dosya": str(path),
        "not": "apply=True olursa: S3 PUT uploadUrl → PUT /products/import",
    }
    if not apply:
        return plan
    up_url = presign.get("uploadUrl", "")
    with httpx.Client(timeout=120) as c:
        resp = c.put(up_url, content=path.read_bytes(),
                     headers={"Content-Type": "application/octet-stream"})
        if resp.status_code >= 400:
            return {"ok": False, "adim": "s3-put", "http": resp.status_code}
    imp = panel.req("PUT", "/products/import",
                    body={"fileName": path.name,
                          "baseDirectory": base_directory,
                          **{k: v for k, v in presign.items()
                             if k not in ("uploadUrl", "downloadUrl")}})
    return {"ok": imp["status"] in (200, 201), "adim": "import",
            "status": imp["status"], "yanit": imp["body"][:400]}


def update_price_stock(panel: Panel, items: list[dict], apply: bool = False) -> dict:

    result: dict = {"denenen": [], "sonuc": None}

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from src import vault
        from src.trendyol_api import TrendyolAPI
        acc = vault.load_credentials()["accounts"]["trendyol"]
        api = TrendyolAPI(acc["seller_id"], acc["api_key"], acc["api_secret"])
        if apply:
            result["sonuc"] = api.update_price_stock(items)
        result["denenen"].append("REST: hazır (ban'lıysa hata verir)")
        if apply:
            result["yol"] = "REST"
            return result
    except Exception as e:
        result["denenen"].append(f"REST: {type(e).__name__}: {str(e)[:120]}")

    result["denenen"].append("PANEL: PUT /products/price-and-inventory")
    if apply:
        r = panel.req("PUT", "/products/price-and-inventory", body={"items": items})
        result["sonuc"] = {"status": r["status"], "body": r["body"][:400]}
        result["yol"] = "PANEL"
    return result


def update_product_fields(panel: Panel, barkod: str,
                          edits: dict[str, Any], apply: bool = False,
                           tmp_dir: str | Path = "data") -> dict:

    tmp = Path(tmp_dir)
    tmp.mkdir(exist_ok=True)
    out = tmp / f"guncelle_{barkod}.xlsx"

    t0 = int(time.time() * 1000)
    q = panel.export_queue(barcode=barkod)
    if q["status"] not in (200, 201):
        return {"ok": False, "adim": "export-queue", "yanit": q}

    h = panel.export_wait(t0)
    if not h:
        return {"ok": False, "adim": "export-bekleme", "yanit": "zaman aşımı (160sn)"}
    with httpx.Client(timeout=120, follow_redirects=True) as c:
        dl = c.get(h["url"])
        dl.raise_for_status()
        out.write_bytes(dl.content)

    n = patch_in_place(out, out, {str(barkod): edits})
    if n != 1:
        return {"ok": False, "adim": "patch", "yamalanan": n,
                "not": "exportta barkod bulunamadı (filtre çalışmadı?)"}

    return import_xlsx(panel, out, apply=apply)
