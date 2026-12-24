"""Praćenje objavljenih tekstova (engine/prati.py, korak 5d u engine/run.py).

  python -m unittest tests.test_prati
"""
import ast
import builtins
import json
import symtable
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import prati  # noqa: E402
from engine.util import now_utc  # noqa: E402


def tekst(**k):
    return {"id": "a", "slug": "a", "kind": "autorski", "prati": True, "headline": "Milenijum tim", "lead": "", "body": ["Prvi."],
            "prati_pojmovi": ["Milenijum tim"], "sources": [], "published": now_utc().isoformat(), **k}


def stavka(link="https://n1info.rs/a?utm=1", naslov="Nova optužnica: Milenijum tim"):
    """Vest u obliku koji vraća fetch.fetch_all: adresa je u polju link."""
    return {"title": naslov, "link": link, "source_name": "N1", "summary": "", "published": now_utc().isoformat()}


class Pisac:
    def __init__(self, odgovor):
        self.odgovor, self.poziva = odgovor, 0

    def azuriranje(self, a, nove):
        self.poziva += 1
        return self.odgovor


class Pracenje(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.red = Path(d.name) / "azuriranja.json"
        for p in (mock.patch.object(prati, "RED", self.red), mock.patch.object(prati, "adresa_radi", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def prodji(self, pisac, a, *stavke):
        return prati.prodji(None, pisac, [a], list(stavke), lambda x: None)

    def test_autorski_tekst_dobija_nacrt_za_odobrenje(self):
        a, w = tekst(), Pisac({"naslov": "Ažurirano", "pasusi": ["Prema pisanju N1, novo."]})
        self.assertEqual(self.prodji(w, a, stavka())[0]["ishod"], "ceka odobrenje")
        red = json.loads(self.red.read_text(encoding="utf-8"))
        self.assertEqual((red[0]["clanak"], red[0]["stanje"], red[0]["izvori"][0]["url"]), ("a", "ceka", "https://n1info.rs/a?utm=1"))
        self.assertEqual(a["body"], ["Prvi."])           # objavljeni tekst se ne dira
        self.prodji(w, a, stavka())
        self.assertEqual(w.poziva, 1)                    # ista vest se ne obrađuje dvaput

    def test_prazan_odgovor_se_pamti_a_greska_ponavlja(self):
        for odgovor, poziva in (({"pasusi": []}, 1), (None, 2)):
            a, w = tekst(), Pisac(odgovor)
            self.prodji(w, a, stavka())
            self.prodji(w, a, stavka())
            self.assertEqual(w.poziva, poziva)
        self.assertFalse(self.red.exists())

    def test_vest_o_drugoj_temi_se_ne_uzima(self):
        w = Pisac({"pasusi": ["x"]})
        self.assertEqual(self.prodji(w, tekst(), stavka(naslov="Vreme sutra")), [])
        self.assertEqual(w.poziva, 0)


class ImenaUMotoru(unittest.TestCase):
    def test_run_nema_nepoznatih_imena(self):
        """Ime koje nigde ne postoji (w umesto writer) try/except sakrije u logu; ovde pada test."""
        izvor = (ROOT / "engine" / "run.py").read_text(encoding="utf-8")
        modul = symtable.symtable(izvor, "run.py", "exec")
        poznata = {s.get_name() for s in modul.get_symbols() if s.is_assigned() or s.is_imported()} | set(dir(builtins)) | {"__file__"}
        poznata |= {n.name for n in ast.parse(izvor).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        lose = set()

        def obidji(t):
            lose.update(s.get_name() for s in t.get_symbols() if s.is_global() and s.is_referenced() and s.get_name() not in poznata)
            for c in t.get_children():
                obidji(c)
        obidji(modul)
        self.assertEqual(lose, set())


if __name__ == "__main__":
    unittest.main()
