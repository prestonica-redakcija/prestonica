"""Obećanja pod lupom: na stranu ne sme tvrdnja bez izvora, a greška u podacima ne sme da obori izgradnju.

  python -m unittest tests.test_obecanja
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import obecanja  # noqa: E402

RED = {"naslov": "N", "citat": "C", "izvor": "I", "link": "https://primer.rs", "rok": "Ceo mandat", "odlucuje": "sam", "ko": "K",
       "status": "zakletva", "merilo": "M"}


class Obecanja(unittest.TestCase):
    def test_pravi_podaci_su_svi_ispravni(self):
        import yaml
        sirovo = yaml.safe_load((ROOT / "config" / "obecanja.yaml").read_text(encoding="utf-8"))
        d = obecanja.ucitaj()
        self.assertEqual(len(d["obecanja"]), len(sirovo["obecanja"]))
        self.assertEqual(len(d["projekti"]), len(sirovo["projekti"]))

    def test_red_bez_izvora_ili_sa_pogresnim_statusom_se_preskace(self):
        d = obecanja.pripremi({"obecanja": [RED, {**RED, "link": ""}, {**RED, "status": "gotovo"}]})
        self.assertEqual(len(d["obecanja"]), 1)

    def test_brojke_prate_statuse(self):
        d = obecanja.pripremi({"obecanja": [RED, {**RED, "status": "kasni"}, {**RED, "status": "ispunjeno"}]})
        self.assertEqual([n for n, _ in d["brojke"]], [3, 0, 1, 1, 0])

    def test_pokvaren_fajl_ne_obara_izgradnju(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "o.yaml"
            f.write_text("obecanja: [", encoding="utf-8")
            self.assertIsNone(obecanja.ucitaj(f))


if __name__ == "__main__":
    unittest.main()
