"""Kvota za rubriku Svet i prednost gradskih vesti (Daniel, 25.12.2026).

  python -m unittest tests.test_kvota
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, kvota, rank  # noqa: E402
from engine.util import now_utc  # noqa: E402

CFG = SimpleNamespace(portal={"kvota_rubrika": {"svet": {"najvise": 2, "sati": 6, "uvek_od_skora": 6, "uvek_od_vaznosti": 8}}})


def vest(sati, sekcija="svet", **k):
    return {"section": sekcija, "kind": "vest", "published": (now_utc() - timedelta(hours=sati)).isoformat(), **k}


def prica(hint, link="https://m.rs/a"):
    return {"section_hint": hint, "items": [{"link": link}]}


class Kvota(unittest.TestCase):
    def test_broji_samo_prozor_i_vidljive(self):
        a = [vest(1), vest(7), vest(1, hidden=True), vest(1, "politika")]
        self.assertEqual(kvota.slobodno(CFG, a, "svet"), 1)
        self.assertIsNone(kvota.slobodno(CFG, a, "politika"))

    def test_ostaje_najjaca_i_ostale_rubrike(self):
        k = [(5, prica("svet")), (4, prica("politika")), (3, prica("svet")), (2, prica("ekonomija", "https://t.rs/ekonomija/svet/1"))]
        self.assertEqual([s for s, _ in kvota.prosejaj(CFG, [vest(1)], k)], [5, 4])

    def test_vrlo_jaka_prica_prolazi(self):
        puno = [vest(1), vest(2)]
        self.assertEqual(len(kvota.prosejaj(CFG, puno, [(7, prica("svet")), (5, prica("svet"))])), 1)
        self.assertFalse(kvota.preko(CFG, puno, vest(0, importance=8), 3))
        self.assertTrue(kvota.preko(CFG, puno, vest(0, importance=5), 3))
        self.assertFalse(kvota.preko(CFG, puno, vest(0, "sport", importance=5), 3))

    def test_bez_podesavanja_nema_kvote(self):
        k = [(1, prica("svet"))] * 9
        self.assertEqual(len(kvota.prosejaj(SimpleNamespace(portal={}), [], k)), 9)


class Gradska(unittest.TestCase):
    def test_naslov(self):
        cfg = config.load()
        def g(n):
            return rank.gradska({"items": [{"title": n}]}, cfg)
        self.assertTrue(g("Zemun: radovi menjaju trasu autobusa"))
        self.assertTrue(g("Beograd bez vode u sredu, spisak ulica"))
        self.assertFalse(g("Ambasador Nemačke stigao u Beograd"))
        self.assertFalse(g("Tramp potpisao ukaz"))


if __name__ == "__main__":
    unittest.main()
