"""Jedan loš odgovor modela ne sme da obori osvežavanje (P14, 25.12.2026).

  python -m unittest tests.test_los_odgovor
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config  # noqa: E402
from engine.run import make_article  # noqa: E402
from engine.writer import sredi_odgovor  # noqa: E402

DOBAR = {"preskoci": False, "rubrika": "politika", "naslov": "Naslov vesti", "uvod": "Uvod.", "pasusi": ["Prvi.", "Drugi."],
         "oznake": ["izbori"], "vaznost": 5, "foto_upit_en": ""}


class LosOdgovor(unittest.TestCase):
    def test_bez_obaveznog_polja_se_preskace(self):
        for polje in ("naslov", "uvod", "pasusi"):
            self.assertIsNone(sredi_odgovor({k: v for k, v in DOBAR.items() if k != polje}), polje)
            for prazno in (None, "", " ", [], {}):
                self.assertIsNone(sredi_odgovor({**DOBAR, polje: prazno}), (polje, prazno))
        for out in (None, {}, []):
            self.assertIsNone(sredi_odgovor(out))

    def test_preskoci_ostaje_preskoci(self):
        self.assertTrue(sredi_odgovor({"preskoci": True, "razlog": "reklama"})["preskoci"])

    def test_dobar_odgovor_ostaje_isti(self):
        out = sredi_odgovor(DOBAR)
        for k, v in DOBAR.items():
            self.assertEqual(out[k], v, k)

    def test_pogresan_tip_sporednih_polja_ne_rusi_clanak(self):
        out = sredi_odgovor({**DOBAR, "oznake": "izbori, Beograd", "osobe": None, "mesta": '["Niš"]', "pretrage": [None, 3, "a"],
                             "rubrika": ["politika"], "vaznost": None, "pasusi": "Prvi.\n\nDrugi."})
        a = make_article(out, "vest", config.load(), [], [], "2026-12-25T12:00:00+00:00")
        self.assertEqual((a["tags"], a["people"], a["places"], a["body"], a["section"]),
                         (["izbori", "Beograd"], [], ["Niš"], ["Prvi.", "Drugi."], "politika"))


if __name__ == "__main__":
    unittest.main()
