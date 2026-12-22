"""Check optional brand monitoring with synthetic, isolated inputs."""
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from src.ty_ipr_surekli import Tarama


class MonitoringTests(unittest.TestCase):
    def test_without_archive_no_worker_starts(self):
        with tempfile.TemporaryDirectory() as root:
            scanner = Tarama(root, None, None)
            self.assertFalse(scanner.ayar(True)["acik"])
            scanner.baslat()
            self.assertIsNone(scanner.isci)
            self.assertEqual(scanner.tur()["status"], "error")
            self.assertFalse(list(Path(root).iterdir()))

    def test_local_archive_loads_categories(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "data"
            data.mkdir()
            with ZipFile(data / "ipr_model_onizleme.zip", "w") as archive:
                archive.writestr("adaylar.json", '{"saticilar": [], "hakemOzet": {}}')
                archive.writestr("kategoriler.json", '["fixture"]')
            scanner = Tarama(root, None, None)
            self.assertEqual(scanner.kategoriler, ["fixture"])
            self.assertTrue(scanner.hazir)
