"""Cena goriva: ručni upis i izvor nafta.hr (P17), 28.12.2026.

  python -m unittest tests.test_gorivo
"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, widgets  # noqa: E402

BG = ZoneInfo("Europe/Belgrade")


def izvor(dizel=226, benzin=187, do="2027-01-01"):
    return {"cene": [{"naziv": "Evrodizel", "cena": dizel, "min": dizel}, {"naziv": "BMB 95", "cena": benzin, "min": benzin},
                     {"naziv": "Autoplin", "cena": 120, "min": 119}], "do": "x", "do_iso": do}


def upis(dizel=230, benzin=191, od=date(2027, 1, 1), do=date(2027, 1, 8), **k):
    return {"od": od, "do": do, "izvor": "https://primer.rs/vest", "cene": {"Evrodizel": dizel, "BMB 95": benzin}, **k}


def izbor(iz, u, *sada):
    d = widgets._gorivo_izbor(iz, widgets._gorivo_upis(u) if u else None, datetime(*sada, tzinfo=BG))
    return d and ({c["naziv"]: c["cena"] for c in d["cene"]}, d["do"] if d["do"] != "x" else "izvor", d["isteklo"])


class Izbor(unittest.TestCase):
    def test_upis_ceka_petak_u_15h(self):
        self.assertEqual(izbor(izvor(), upis(), 2027, 1, 1, 14, 59)[0]["Evrodizel"], 226)
        cene, do, isteklo = izbor(izvor(), upis(), 2027, 1, 1, 15, 0)
        self.assertEqual((cene, do, isteklo), ({"Evrodizel": 230, "BMB 95": 191, "Autoplin": 120}, "8.1.", False))

    def test_izvor_se_vraca(self):
        for iz in (izvor(230, 191, "2027-01-08"), izvor(233, 195, "2027-01-15")):
            self.assertEqual(izbor(iz, upis(), 2027, 1, 16, 9)[1], "izvor")

    def test_isti_period_druga_cena(self):
        self.assertEqual(izbor(izvor(226, 187, "2027-01-08"), upis(), 2027, 1, 4, 9)[0]["Evrodizel"], 230)

    def test_bez_izvora_i_istek(self):
        self.assertEqual(izbor(None, upis(), 2027, 1, 2, 9)[0], {"Evrodizel": 230, "BMB 95": 191})
        self.assertTrue(izbor(izvor(), None, 2027, 1, 1, 15, 0)[2])
        self.assertIsNone(izbor(None, None, 2027, 1, 1, 15, 0))


class Upis(unittest.TestCase):
    def test_los_upis(self):
        for u in (None, {}, upis(dizel=2300), upis(dizel="230"), upis(izvor=""), upis(do=date(2026, 12, 25)), upis(od="petak"),
                  upis(cene={"Evrodizel": 230}), upis(cene={"Evrodizel": 230, "BMB 95": 190, "Dizel": 200})):
            with self.assertRaises(ValueError):
                widgets._gorivo_upis(u)

    def test_fajl_u_repou_je_ispravan(self):
        widgets._gorivo_upis(config._yaml("gorivo.yaml"))

    def test_los_fajl_ne_rusi_portal(self):
        with mock.patch.object(config, "_yaml", side_effect=OSError("nema")), \
                mock.patch.object(widgets, "_gorivo_izvor", return_value=izvor()):
            self.assertEqual(widgets.gorivo()["cene"][0]["cena"], 226)


class Izvor(unittest.TestCase):
    def test_parse(self):
        t = ("Ove cene će važiti do 01.01.2027. u 14:59h. Eurodizel Kompanija EUR DIN NIS 1,93 € 226,00 RSD MOL 226,00 RSD "
             "BMB 95 Benzin Kompanija EUR DIN NIS 187,00 RSD")
        d = widgets._gorivo_parse(t)
        self.assertEqual((d["do"], d["do_iso"], [c["cena"] for c in d["cene"]]), ("1.1.", "2027-01-01", [226, 187]))

    def test_kes(self):
        """Važeći cenovnik se čuva 6 sati, istekao pola sata."""
        for do, star_min, ocekivano in (("2099-01-01", 60, 0), ("2099-01-01", 400, 1), ("2020-01-03", 20, 0), ("2020-01-03", 60, 1)):
            with tempfile.TemporaryDirectory() as t, mock.patch.object(config, "ROOT", Path(t)), \
                    mock.patch.object(widgets.requests, "get", side_effect=OSError) as get:
                cf = Path(t) / ".og-cache" / "gorivo.json"
                cf.parent.mkdir()
                cf.write_text(json.dumps(izvor(do=do)), encoding="utf-8")
                os.utime(cf, (time.time() - star_min * 60,) * 2)
                self.assertEqual(widgets._gorivo_izvor()["cene"][0]["cena"], 226)
                self.assertEqual(get.call_count, ocekivano, (do, star_min))


if __name__ == "__main__":
    unittest.main()
