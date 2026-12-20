"""No network, real orders or private catalog data are required."""
import unittest

from tomaxwebb.desi_gozlem import rapor, siparis_gozlemi
from tomaxwebb.paket import paket_bilgisi, paket_fiyat, paket_stok


def observation(order, value, timestamp=1):
    return {"no": order, "desi": value, "ts": timestamp}


class PackageTest(unittest.TestCase):
    def test_units_per_pack(self):
        name = "Örnek vida (5 Adet)"
        self.assertEqual(paket_fiyat(name), 5)
        self.assertEqual(paket_stok(name), 5)

    def test_single_item(self):
        self.assertEqual(paket_fiyat("Örnek vida"), 1)
        self.assertIsNone(paket_stok("Örnek vida"))

    def test_length_for_bulk_sales(self):
        result = paket_bilgisi("Örnek kablo (10 m)", "Örnek kablo")
        self.assertEqual((result["n"], result["stok"], result["birim"]), (10, 10, "metre"))

    def test_already_priced_by_roll(self):
        self.assertEqual(paket_fiyat("Örnek kablo (10 m)", "Örnek kablo 10 m"), 1)

    def test_measurement_tool_is_not_a_pack(self):
        self.assertEqual(paket_fiyat("Şerit metre (5 m)"), 1)


class ShipmentTest(unittest.TestCase):
    def test_invalid_measurements(self):
        for value in [None, 0, -1, "NaN", "inf", "abc"]:
            with self.subTest(value=value):
                self.assertIsNone(siparis_gozlemi(observation("HB-DEMO", value)))

    def test_conflicting_channel_label(self):
        self.assertIsNone(siparis_gozlemi(dict(observation("N11-DEMO", 1), pz="HB")))

    def test_single_channel_is_not_compared(self):
        sample = {"SKU-A": {"desiler": [observation("HB-DEMO", 1)]}}
        result = rapor(sample, lambda channel, barcode: None)
        self.assertEqual(result["karsilastirilan"], 0)

    def test_latest_measurement_per_channel(self):
        sample = {"SKU-A": {"desiler": [
            observation("HB-NEW", 2, 30), observation("HB-OLD", 1, 10),
            observation("N11-DEMO", 2, 20),
        ]}}
        result = rapor(sample, lambda channel, barcode: None)
        self.assertEqual(result["anlasan"], 1)
        self.assertEqual(result["cakisan"], [])

    def test_match_separate_barcodes_to_same_item(self):
        sample = {
            "SKU-A": {"desiler": [observation("HB-DEMO", 1)]},
            "SKU-B": {"desiler": [observation("N11-DEMO", 2)]},
        }
        result = rapor(sample, lambda channel, barcode: "DEMO-1")
        self.assertEqual(result["cakisan_adet"], 1)
        self.assertEqual(result["cakisan"][0]["pzler"], {"hb": 1.0, "n11": 2.0})

    def test_rejected_mapping_is_skipped(self):
        sample = {"SKU-A": {"desiler": [observation("HB-DEMO", 1)]}}
        result = rapor(sample, lambda channel, barcode: False)
        self.assertEqual(result["toplam_urun"], 0)


if __name__ == "__main__":
    unittest.main()
