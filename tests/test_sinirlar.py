"""Regression tests using synthetic orders and catalog entries."""
import unittest

from tomaxwebb.desi_gozlem import rapor, siparis_gozlemi
from tomaxwebb.paket import fiyat_paketi, paket_bilgisi, paket_fiyat, paket_stok


class PackageLimits(unittest.TestCase):
    def test_zero_units_do_not_zero_price(self):
        label = "Örnek (0 adet)"
        self.assertEqual(paket_fiyat(label), 1)
        self.assertEqual(paket_bilgisi(label)["n"], 1)
        self.assertEqual(fiyat_paketi(label), 1)

    def test_ignore_negative_snapshot(self):
        self.assertEqual(fiyat_paketi("Tek parça", snap_paket=-5), 1)

    def test_do_not_treat_suffix_of_long_number_as_pack_size(self):
        self.assertIsNone(paket_stok("Model 10123'lü"))

    def test_apostrophe_is_only_a_stock_hint(self):
        label = "Örnek 5’li"
        self.assertEqual(paket_stok(label), 5)
        self.assertEqual(paket_fiyat(label), 1)


class ShipmentLimits(unittest.TestCase):
    def test_boolean_is_not_a_measurement(self):
        self.assertIsNone(siparis_gozlemi({"no": "TY-DEMO", "desi": True}))

    def test_mixed_product_code_and_barcode(self):
        def lookup(channel, barcode):
            return 100 if barcode == "A" else None

        observations = [{"no": "HB-A", "desi": 1}, {"no": "N11-A", "desi": 2}]
        pool = {"A": {"desiler": observations},
                "B": {"desiler": [{"no": "HB-B", "desi": 1}, {"no": "N11-B", "desi": 2}]}}
        report = rapor(pool, lookup)
        self.assertEqual(report["cakisan_adet"], 2)
        self.assertCountEqual([row["barkod"] for row in report["cakisan"]], ["A", "B"])

    def test_catalog_value_alone_is_not_an_order(self):
        self.assertIsNone(siparis_gozlemi({"desi": 2, "pz": "HB"}))


if __name__ == "__main__":
    unittest.main()
