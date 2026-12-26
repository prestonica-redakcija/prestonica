"""Stalne strane po temama (Daniel, 26.12.2026).

  python -m unittest tests.test_teme
"""
import sys
import unittest
from datetime import timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, teme  # noqa: E402

T = {t["kljuc"]: t for t in teme.ucitaj(config.load())}


def u(kljuc, naslov, rubrika="ekonomija"):
    return teme.pripada(T[kljuc], {"headline": naslov, "section": rubrika})


class Pripadnost(unittest.TestCase):
    def test_pogodak(self):
        self.assertTrue(u("baric", "Meštani Bariča nemaju gde da se vrate"))
        self.assertTrue(u("baric", "Експлозија у Првој искри: нови извештај"))
        self.assertTrue(u("nis", "MOL čeka dozvolu za kupovinu NIS-a"))
        self.assertTrue(u("struja", "Šta znači zahtev EPS-a za poskupljenje struje"))
        self.assertTrue(u("expo", "Analiza: sednica pet odbora o EXPO-u"))
        self.assertTrue(u("grejanje", "Uži centar Beograda bez grejanja"))

    def test_slicne_reci_ne_ulaze(self):
        self.assertFalse(u("baric", "Marko Barić novi trener"))
        self.assertFalse(u("nis", "Niš: uhapšeno šest osoba"))
        self.assertFalse(u("struja", "Epstin: novi dokumenti"))
        self.assertFalse(u("expo", "Brnabić: ekspoze je gotov"))
        self.assertFalse(u("struja", "Australija: domaćinstva bez struje", "svet"))


class Hronologija(unittest.TestCase):
    def test_najvaznije_po_danu(self):
        v = [{"published": f"2026-12-2{d}T1{n}:00:00+00:00", "importance": n + 1} for d in (1, 2) for n in range(5)]
        h = teme.hronologija(v, timezone.utc, na_dan=2)
        self.assertEqual([d.day for d, _ in h], [22, 21])
        self.assertEqual([a["importance"] for a in h[0][1]], [5, 4])


if __name__ == "__main__":
    unittest.main()
