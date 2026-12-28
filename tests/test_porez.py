"""Kalkulator „Gde ide tvoj porez“.   python -m unittest tests.test_porez"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import porez  # noqa: E402


class Porez(unittest.TestCase):
    def test_stavke_daju_ukupan_budzet(self):
        p = porez.ucitaj(ROOT)
        self.assertEqual(sum(s["mil"] for s in p["stavke"]), p["budzet"]["ukupno_mil"])
        self.assertEqual(len({s["k"] for s in p["stavke"]}), len(p["stavke"]))
        self.assertEqual(p["stavke"][0]["mil"], max(s["mil"] for s in p["stavke"]))     # traka se meri prema prvoj

    def test_pogresan_zbir_se_odbija(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "config").mkdir()
            f = Path(d) / "config" / "porez.yaml"
            shutil.copyfile(ROOT / "config" / "porez.yaml", f)
            f.write_text(f.read_text(encoding="utf-8").replace("mil: 334571", "mil: 434571"), encoding="utf-8")
            with self.assertRaises(ValueError):
                porez.ucitaj(Path(d))


if __name__ == "__main__":
    unittest.main()
