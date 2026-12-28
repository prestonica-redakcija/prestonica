"""Bez TV snimaka (Daniel, 28.12.2026): TV gostovanja koja stranka ponovo otpremi ne ulaze u Videoteku ni u Dnevnik.

  python -m unittest tests.test_bez_tv
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tv"))

import dnevnik as DN  # noqa: E402
import videoteka as VT  # noqa: E402

NPS, SKUPSTINA = "UCMcEyUEVMBONmsi-JoQM_eg", "UCghngrfQwzJ4aaPZ-UgNIZQ"
K = yaml.safe_load((ROOT / "config" / "videoteka.yaml").read_text())


def stavka(vid, kanal, kat, naslov, prenos, **jos):
    return {"id": vid, "kanal": kanal, "kat": kat, "naslov": naslov, "prenos": prenos, "trajanje": 1800.0, "pokusaji": 0,
            "status": "ceka", "kraj": (VT.sad() - timedelta(hours=5)).isoformat(), **jos}


class BezTV(unittest.TestCase):
    GOST = "Pavlović: Beograd tone u dugove, dok milioni evra odlaze na koruptivne poslove"

    def test_otpremljen_klip_stranke_ne_ulazi(self):
        self.assertIsNone(VT.kategorija(K, NPS, self.GOST, False, 1800))

    def test_prenos_stranke_i_skupstina_ulaze(self):
        self.assertEqual(VT.kategorija(K, NPS, "Konferencija za novinare", True, 1800)["id"], "opozicija")
        self.assertEqual(VT.kategorija(K, SKUPSTINA, "Peta sednica Odbora za odbranu", False, 1800)["id"], "skupstina-odbori")

    def test_vec_u_redu_se_ne_obradjuje(self):
        st = {"v": {"a": stavka("a", NPS, "opozicija", self.GOST, False)}}
        self.assertIsNone(VT.sledeci(st, K))
        st["v"]["b"] = stavka("b", SKUPSTINA, "skupstina-odbori", "Peta sednica Odbora za odbranu", False)
        self.assertEqual(VT.sledeci(st, K)["id"], "b")

    def test_rucni_nalog_i_dalje_radi(self):
        st = {"v": {"a": stavka("a", NPS, "opozicija", self.GOST, False, prednost=True)}}
        self.assertEqual(VT.sledeci(st, K)["id"], "a")

    def test_dnevnik_zna_sve_stranke_iz_videoteke(self):
        op = next(c for c in K["kategorije"] if c["id"] == "opozicija")
        self.assertEqual(set(op["kanal"]), DN.STRANKE)


if __name__ == "__main__":
    unittest.main()
