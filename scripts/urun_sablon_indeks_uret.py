from __future__ import annotations

import argparse
import collections
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

from src.urun_excel import sablon

VARSAYILAN_RAPOR = KOK / "data" / "_sablon_indeks_raporu.md"


def _rapor_yolu(arg: str | None) -> Path:
    return Path(arg) if arg else VARSAYILAN_RAPOR


def rapor_yaz(sonuc: dict, toplam_sn: float, yol: Path) -> None:
    sat = ["# Şablon indeksi raporu", "",
           "Üretim: %s · toplam süre %.1f sn · %d şablon · %d anomali kaydı" % (
               sonuc["uretim"], toplam_sn, len(sonuc["sablonlar"]), len(sonuc["anomaliler"])), ""]
    sat += ["## Pazaryeri özeti (okuma süresi, zorunlu kolon dağılımı)", "",
            "| pazaryeri | dosya | süre sn | sn/dosya | zorunlu kolon sayısı dağılımı |", "|---|---|---|---|---|"]
    dag = collections.defaultdict(collections.Counter)
    for k in sonuc["sablonlar"]:
        dag[k["pazaryeri"]][k["zorunlu_sayisi"]] += 1
    for pz, s in sonuc["sureler"].items():
        d = ", ".join("%d: %d şablon" % (n, c) for n, c in sorted(dag[pz].items()))
        sat.append("| %s | %d | %.2f | %.3f | %s |" % (pz, s["dosya"], s["sn"], s["sn"] / max(1, s["dosya"]), d))
    sat += ["", "## Anomaliler", ""]
    tur = collections.Counter((a["pazaryeri"], a["tur"]) for a in sonuc["anomaliler"])
    if not tur:
        sat.append("Anomali yok.")
    for (pz, t), n in sorted(tur.items()):
        sat.append("- **%s / %s**: %d" % (pz, t, n))
    sat.append("")
    for a in sonuc["anomaliler"]:
        sat.append("- `%s` · %s · %s · %s" % (a["pazaryeri"], a["dosya"], a["tur"], str(a["ayrinti"])[:200]))
    kop = [a for a in sonuc["anomaliler"] if a["tur"] == "ayni_kategori_kimligi"]
    sat += ["", "## Aynı kategori kimliğini paylaşan dosyalar (%d)" % len(kop), ""]
    for a in kop:
        sat.append("- %s: %s" % (a["pazaryeri"], a["ayrinti"]))
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text("\n".join(sat) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pazaryeri", help="virgülle ayrılmış (varsayılan: hepsi)")
    ap.add_argument("--cikti", help="indeks JSON yolu (varsayılan: data/sablonlar/kategori/_indeks.json)")
    ap.add_argument("--rapor", help="anomali raporu (.md)")
    ap.add_argument("--sessiz", action="store_true", help="dosya dosya ilerleme yazma")
    ap.add_argument("--kati", action="store_true", help="anomali varsa çıkış kodu 1 (varsayılan: yalnız okuma hatasında hata kodu)")
    a = ap.parse_args(argv)
    pzs = [p.strip() for p in a.pazaryeri.split(",")] if a.pazaryeri else None
    t0 = time.time()
    son = [0.0]

    def ilerleme(m):
        if not a.sessiz and time.time() - son[0] > 2.0:
            son[0] = time.time()
            print("  ...", m, flush=True)

    sonuc = sablon.indeks_uret(cikti=a.cikti, pazaryerleri=pzs, ilerleme=ilerleme)
    toplam = time.time() - t0
    cikti = Path(a.cikti) if a.cikti else sablon.INDEKS_YOLU
    print("indeks: %s  (%d şablon, %.1f sn)" % (cikti, len(sonuc["sablonlar"]), toplam))
    dag = collections.defaultdict(collections.Counter)
    for k in sonuc["sablonlar"]:
        dag[k["pazaryeri"]][k["zorunlu_sayisi"]] += 1
    for pz, s in sonuc["sureler"].items():
        print("  %-12s dosya=%-3d %6.1f sn  zorunlu dağılımı: %s" % (
            pz, s["dosya"], s["sn"], dict(sorted(dag[pz].items()))))
    hatalar = [x for x in sonuc["anomaliler"] if x["tur"] == "okuma_hatasi"]
    for x in sonuc["anomaliler"]:
        print("  ANOMALİ [%s] %s: %s -> %s" % (x["pazaryeri"], x["dosya"], x["tur"], str(x["ayrinti"])[:140]))
    rapor = _rapor_yolu(a.rapor)
    rapor_yaz(sonuc, toplam, rapor)
    print("rapor:", rapor)
    if hatalar:
        return 2
    return 1 if (a.kati and sonuc["anomaliler"]) else 0


if __name__ == "__main__":
    sys.exit(main())
