from . import ptt_amazon as _pa


def cikar(alan_etiketi, urun_adi, kategori=None, secenekler=None, master_satiri=None):

    return _pa.cikar_pz("ptt", alan_etiketi, urun_adi, kategori, secenekler, master_satiri)
