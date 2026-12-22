import threading

SINIR = 500
_KILIT = threading.Lock()
_DEFTER = {}
_TASAN = [0]


def kaydet(kaynak, mesaj):

    anahtar = (str(kaynak), str(mesaj)[:300])
    with _KILIT:
        if anahtar in _DEFTER:
            _DEFTER[anahtar] += 1
        elif len(_DEFTER) < SINIR:
            _DEFTER[anahtar] = 1
        else:
            _TASAN[0] += 1


def liste():

    with _KILIT:
        satirlar = [{"kaynak": k, "mesaj": m, "adet": n} for (k, m), n in _DEFTER.items()]
        tasan = _TASAN[0]
    satirlar.sort(key=lambda d: (-d["adet"], d["kaynak"], d["mesaj"]))
    if tasan:
        satirlar.append({"kaynak": "_uyari", "mesaj": "defter dolu: %d farklı uyarı atlandı" % tasan, "adet": tasan})
    return satirlar


def temizle():
    with _KILIT:
        _DEFTER.clear()
        _TASAN[0] = 0
