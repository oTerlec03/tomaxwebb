from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
BASE = ("https://apigw.trendyol.com/partner/"
        "sellereng-scout-scw-pricing-scout-bff/pricing-scouts")
TOKEN_JS = "document.cookie.match(/auth_token=([^;]+)/)?.[1] || ''"


class Panel:
    def __init__(self, page):
        self.page = page
        self.token = page.evaluate(TOKEN_JS)
        if not self.token:

            print("auth_token yok — sayfa yenileniyor (token refresh)…")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            self.token = page.evaluate(TOKEN_JS)
        if not self.token:
            raise RuntimeError("auth_token alınamadı — panele yeniden login gerekli")

    def get(self, path: str):
        r = self.page.evaluate(
            """async ([url, tok]) => {
                const r = await fetch(url, {headers: {authorization: 'Bearer ' + tok,
                                                      accept: 'application/json'}});
                return {status: r.status, body: await r.text()};
            }""",
            [BASE + path, self.token],
        )
        if r["status"] != 200:
            raise RuntimeError(f"GET {path} → {r['status']}: {r['body'][:200]}")
        return json.loads(r["body"])

    def put(self, path: str, body: dict):
        r = self.page.evaluate(
            """async ([url, tok, body]) => {
                const r = await fetch(url, {
                    method: 'PUT',
                    headers: {authorization: 'Bearer ' + tok,
                              'Content-Type': 'application/json',
                              accept: 'application/json'},
                    body: JSON.stringify(body)});
                return {status: r.status, body: await r.text()};
            }""",
            [BASE + path, self.token, json.dumps(body)],
        )
        return r


def find_page(br):
    for pg in br.contexts[0].pages:
        if "partner.trendyol.com" in (pg.url or "") and "login" not in pg.url:
            return pg
    raise RuntimeError("partner.trendyol.com sekmesi yok (Chrome CDP 9222)")


def make_profit_fn(kargo: float):

    from decimal import Decimal
    try:
        from src.cost_engine import CostEngine
        eng = CostEngine()
        known = eng.barcode_map
        kargo_diff = Decimal(str(kargo)) - eng.kargo

        def profit(barcode: str, price: float, commission: float):
            if str(barcode).strip() not in known:
                return None
            d = eng.profit(str(barcode).strip(),
                           Decimal(str(price)), Decimal(str(commission)))
            return float(d["kar"]) + float(kargo_diff)

        return profit, "cost_engine (MASTER+HAM)"
    except Exception as e:
        print(f"UYARI: cost_engine yüklenemedi ({e}) — maliyet=0 fallback, sonuçlar iyimser!")

        def profit(barcode, price, commission):

            return price * (1 - commission / 100.0) - kargo

        return profit, "fallback (maliyet=0)"


def candidates_for(variant: dict) -> list[dict]:

    out = []
    rc = variant.get("rateCardPrice") or {}
    bd = variant.get("badgePrice") or {}
    tp = variant.get("tyPlusPrice") or {}
    fl = variant.get("flash") or {}


    if rc.get("rateCardPriceGroup"):
        for band in ("fourth", "third", "second"):
            b = rc.get(band) or {}
            if b.get("maxPrice") and b.get("commission"):
                out.append({"tip": "rate-card", "band": band,
                            "price": round(b["maxPrice"] - 0.01, 2),
                            "commission": b["commission"],
                            "group": rc["rateCardPriceGroup"],
                            "active": bool(b.get("active"))})
        b1 = rc.get("first") or {}
        if b1.get("minPrice") and b1.get("commission"):
            out.append({"tip": "rate-card", "band": "first",
                        "price": round(b1["minPrice"], 2),
                        "commission": b1["commission"],
                        "group": rc["rateCardPriceGroup"],
                        "active": bool(b1.get("active"))})


    if bd.get("badgePriceGroup"):
        for star in ("threeStar", "twoStar", "oneStar"):
            s = bd.get(star) or {}
            if s.get("maxPrice") and s.get("commission"):
                out.append({"tip": "badge", "band": star,
                            "price": round(s["maxPrice"] - 0.01, 2),
                            "commission": s["commission"],
                            "group": bd["badgePriceGroup"],
                            "active": bool(s.get("active"))})


    if tp.get("id") and tp.get("plusPrice") and tp.get("plusCommission"):
        out.append({"tip": "plus",
                    "price": round(tp["plusPrice"] - 0.01, 2),
                    "commission": tp["plusCommission"],
                    "external_id": tp["id"],
                    "group_id": tp.get("tyPlusGroupId"),
                    "active": bool(tp.get("active"))})


    now_ms = int(time.time() * 1000)
    for opt in fl.get("options") or []:
        if opt.get("lastJoinDate") and now_ms > opt["lastJoinDate"]:
            continue
        if opt.get("price") and opt.get("commission"):
            out.append({"tip": "flash",
                        "price": opt["price"],
                        "commission": opt["commission"],
                        "flash_id": fl.get("flashId"),
                        "available_id": fl.get("availableFlashContentId"),
                        "active": bool(fl.get("active"))})
    return out


def build_payload(variant: dict, cand: dict) -> dict:

    cid = variant["variantInfo"]["contentId"]
    barcode = variant["variantInfo"]["barcode"]
    if cand["tip"] in ("flash", "plus"):
        item = {"barcode": barcode, "price": cand["price"], "contentId": cid}
        if cand["tip"] == "flash":
            item.update({"priceType": "FLASH", "flashId": cand["flash_id"],
                         "availableFlashContentId": cand["available_id"],
                         "flashOptionType": "CUSTOM"})
        else:
            item.update({"priceType": "TY_PLUS",
                         "tyPlusExternalId": cand["external_id"],
                         "tyPlusGroupId": cand["group_id"]})
        return {"_endpoint": "/v2/update", "barcodes": [item]}

    body = {"barcodes": [{"barcode": barcode, "optionType": "CUSTOM"}],
            "price": cand["price"], "scheduled": False,
            "approveFlash": False}
    if cand["tip"] == "rate-card":
        body["rateCardPriceGroup"] = cand["group"]
    else:
        body["badgePriceGroup"] = cand["group"]
    return {"_endpoint": "/update", **body}


def main() -> None:
    ap = argparse.ArgumentParser(description="Trendyol fiyatlandırma kampanya katılımı")
    ap.add_argument("--list", action="store_true", help="sadece envanter/teklif listesi")
    ap.add_argument("--rate-card", action="store_true")
    ap.add_argument("--badge", action="store_true")
    ap.add_argument("--plus", action="store_true")
    ap.add_argument("--flash", action="store_true")
    ap.add_argument("--all", action="store_true", help="dördü birden")
    ap.add_argument("--apply", action="store_true", help="YAZMA (default: dry-run planı)")
    ap.add_argument("--pages", type=int, default=0, help="kaç sayfa çekilsin (0=tümü)")
    ap.add_argument("--size", type=int, default=50)
    ap.add_argument("--limit", type=int, default=0, help="en fazla N katılım uygula")
    ap.add_argument("--min-kar", type=float, default=0.0, help="kâr eşiği (TL)")
    ap.add_argument("--kargo", type=float, default=115.0)
    ap.add_argument("--barkod", type=str, default="", help="tek barkod filtresi")
    args = ap.parse_args()

    tips = set()
    if args.all or args.rate_card:
        tips.add("rate-card")
    if args.all or args.badge:
        tips.add("badge")
    if args.all or args.plus:
        tips.add("plus")
    if args.all or args.flash:
        tips.add("flash")

    profit_fn, engine_name = make_profit_fn(args.kargo)
    print(f"Kâr motoru: {engine_name} | eşik: {args.min_kar} TL | kargo: {args.kargo} TL")

    with sync_playwright() as p:
        br = p.chromium.connect_over_cdp(CDP)
        page = find_page(br)
        panel = Panel(page)


        items, page_i = [], 0
        while True:
            data = panel.get(f"/v2/products?page={page_i}&size={args.size}")
            content = data.get("content", [])
            items.extend(content)
            total_pages = data.get("totalPages", 1)
            print(f"sayfa {page_i + 1}/{total_pages} · toplam {data.get('totalElements')} ürün")
            page_i += 1
            if not content or (args.pages and page_i >= args.pages) or page_i >= total_pages:
                break


        plan, skipped_active, skipped_no_master, skipped_kar = [], 0, 0, 0
        skipped_overlap = 0
        for it in items:
            overlap = bool(it.get("contentInfo", {}).get("overlappingCampaigns"))
            for v in it.get("variants", []):
                barcode = v["variantInfo"]["barcode"]
                if args.barkod and barcode != args.barkod:
                    continue
                if overlap:
                    skipped_overlap += 1
                    continue
                alinandi = set()
                for cand in candidates_for(v):
                    if cand["tip"] not in tips or cand["tip"] in alinandi:
                        continue
                    if cand["active"]:
                        skipped_active += 1
                        continue
                    kar = profit_fn(barcode, cand["price"], cand["commission"])
                    if kar is None:
                        skipped_no_master += 1
                        continue
                    if kar < args.min_kar:
                        skipped_kar += 1
                        continue
                    alinandi.add(cand["tip"])
                    plan.append({"urun": it["contentInfo"]["name"][:44],
                                 "barkod": barcode, "kar": round(kar, 2), **cand,
                                 "payload": build_payload(v, cand)})

        print(f"\n=== PLAN: {len(plan)} katılım · "
              f"zaten aktar: {skipped_active} · MASTER dışı: {skipped_no_master} · "
              f"kâr dışı: {skipped_kar} · çakışan kampanya: {skipped_overlap} ===")
        for i, c in enumerate(plan, 1):
            print(f"{i:3}. [{c['tip']}{('/' + c['band']) if c.get('band') else ''}] "
                  f"{c['urun']} · {c['barkod']} · fiyat {c['price']} · "
                  f"kom %{c['commission']} · kâr {c['kar']} TL")

        if args.list or not tips:
            br.close()
            return

        if not args.apply:
            print("\n(DRY-RUN — uygulamak için --apply)")
            br.close()
            return


        uygula = plan if not args.limit else plan[: args.limit]
        print(f"\n=== UYGULANIYOR: {len(uygula)} katılım ===")
        ok, fail = 0, 0
        for c in uygula:
            payload = {k: v for k, v in c["payload"].items() if k != "_endpoint"}
            r = panel.put(c["payload"]["_endpoint"], payload)
            if r["status"] in (200, 201):
                try:
                    results = json.loads(r["body"])
                    reasons = [fr for x in results for fr in (x.get("failureReasons") or [])]
                except Exception:
                    reasons = []
                if reasons:
                    fail += 1
                    print(f"  FAIL {c['barkod']} ({c['tip']}): {reasons[:2]}")
                else:
                    ok += 1
                    print(f"  OK   {c['barkod']} ({c['tip']}) fiyat={c['price']}")
            else:
                fail += 1
                print(f"  HTTP {r['status']} {c['barkod']}: {r['body'][:160]}")
            time.sleep(0.7)
        print(f"\nSonuç: {ok} başarılı, {fail} hatalı")
        br.close()


if __name__ == "__main__":
    main()
