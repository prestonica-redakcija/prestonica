"""Izborna tišina (Daniel, 23.12.2026).

  python -m unittest tests.test_tisina
"""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import ankete, tisina  # noqa: E402

BG = ZoneInfo("Europe/Belgrade")
U_TISINI = datetime(2026, 12, 26, 12, 0, tzinfo=BG)


def sat(t):
    return mock.patch.object(tisina, "now_utc", return_value=t)


def vest(naslov, uvod="", telo=(), rubrika="politika", kad="2026-12-26T09:00:00+01:00"):
    return {"headline": naslov, "lead": uvod, "body": list(telo), "section": rubrika, "published": kad}


class Period(unittest.TestCase):
    def test_granice(self):
        self.assertFalse(tisina.aktivna(datetime(2026, 12, 24, 23, 0, tzinfo=BG)))
        self.assertTrue(tisina.aktivna(datetime(2026, 12, 25, 0, 0, tzinfo=BG)))
        self.assertTrue(tisina.aktivna(datetime(2026, 12, 27, 19, 59, tzinfo=BG)))
        self.assertFalse(tisina.aktivna(datetime(2026, 12, 27, 20, 0, tzinfo=BG)))

    def test_van_perioda_nista_ne_blokira(self):
        with sat(datetime(2026, 12, 23, 12, 0, tzinfo=BG)):
            self.assertFalse(tisina.zabranjeno(vest("Dačić pozvao građane da glasaju za njega")))
            self.assertFalse(tisina.izvor_zabranjen({"title": "x", "spektar": "stranka"}))
            self.assertFalse(tisina.objava_zabranjena({"grupa": "vlast", "text": "Glasajte"}))
            self.assertTrue(tisina.pocinje_za(3))


class Sadrzaj(unittest.TestCase):
    def setUp(self):
        p = sat(U_TISINI)
        p.start()
        self.addCleanup(p.stop)

    def test_zabranjeno(self):
        for a in (vest("Bogoljub Karić predstavio deset poteza"),
                  vest("Poseta Obrenovcu", "Ministar Ivica Dačić razgovarao je sa učenicima."),
                  vest("Kako teče dan", telo=["Prema izlaznim anketama, razlika je mala."]),
                  vest("Poruka građanima", telo=["Pozvao je građane da glasaju za promene."]),
                  vest("SNS: Srbija mora da pobedi"),
                  vest("Jovanov odgovorio Čupiću"),
                  vest("Brnabić: plenumi su zaustavili povišice")):
            self.assertTrue(tisina.zabranjeno(a), a["headline"])

    def test_dozvoljeno(self):
        for a in (vest("RIK: do 12 časova glasalo 21 odsto birača", "Biračka mesta su otvorena do 20 časova."),
                  vest("Isključenja struje u Beogradu za 26. decembar", rubrika="drustvo"),
                  vest("Francuska: prve projekcije rezultata izbora", rubrika="svet"),
                  vest("Obradović: Panatinaikos u Dubai bez dva igrača", rubrika="sport"),
                  vest("Kurs evra danas 117,2 dinara", rubrika="ekonomija")):
            self.assertFalse(tisina.zabranjeno(a), a["headline"])

    def test_izvori_snimci_objave(self):
        self.assertTrue(tisina.izvor_zabranjen({"title": "Vreme sutra", "spektar": "stranka"}))
        # MUP u uvodu pominje ministra kandidata: izvor sme, gotov tekst se proverava posle
        self.assertFalse(tisina.izvor_zabranjen({"title": "Barič: identifikovane žrtve", "summary": "rekao je Dačić", "spektar": "centar"}))
        self.assertTrue(tisina.snimak_zabranjen({"title": "SNIMAK – KONFERENCIJA JOVANOV I BRNABIĆ", "spektar": "centar"}))
        self.assertFalse(tisina.snimak_zabranjen({"title": "Gde danas nema struje u Beogradu?", "spektar": "centar"}))
        self.assertTrue(tisina.objava_zabranjena({"grupa": "opozicija", "text": "Dobro jutro"}))
        self.assertFalse(tisina.objava_zabranjena({"grupa": "novinari", "text": "Sneg pada u Beogradu"}))

    def test_plejer_skupstine(self):
        snimak = {"yt": "LiC7PtzgKA4", "live": "none", "naslov": "Konferencija za novinare narodne poslanice", "objavljen": "x"}
        self.assertEqual(tisina.skupstina_prikaz(snimak)["yt"], "")
        self.assertEqual(tisina.skupstina_prikaz(dict(snimak, live="live"))["live"], "none")
        sednica = {"yt": "x", "live": "live", "naslov": "Peta sednica Narodne skupštine"}
        self.assertEqual(tisina.skupstina_prikaz(sednica), sednica)
        with sat(datetime(2026, 12, 27, 20, 0, tzinfo=BG)):
            self.assertEqual(tisina.skupstina_prikaz(snimak), snimak)

    def test_stara_vest_se_sklanja(self):
        self.assertTrue(tisina.skloni_sa_naslovne(vest("Karić u Vranju", kad="2026-12-24T18:00:00+01:00")))
        self.assertFalse(tisina.skloni_sa_naslovne(vest("Karić u Vranju", kad="2026-12-01T18:00:00+01:00")))

    def test_stranica_snimka_iz_tisine_je_zatvorena(self):
        nov = {"title": "Karić u Vranju", "spektar": "centar", "published": "2026-12-27T08:00:00+00:00"}
        self.assertTrue(tisina.stranica_snimka_zatvorena(nov))
        # tačno na početku tišine (ponoć po Beogradu) i pre nje
        self.assertTrue(tisina.stranica_snimka_zatvorena(dict(nov, published="2026-12-24T23:00:00+00:00")))
        self.assertFalse(tisina.stranica_snimka_zatvorena(dict(nov, published="2026-12-24T22:59:00+00:00")))
        self.assertFalse(tisina.stranica_snimka_zatvorena(dict(nov, title="Gde danas nema struje u Beogradu?")))
        with sat(datetime(2026, 12, 27, 20, 0, tzinfo=BG)):
            self.assertFalse(tisina.stranica_snimka_zatvorena(nov))

    def test_anketa_redakcije_ceka(self):
        cfg = mock.Mock(portal={"ankete": {"ukljuceno": True, "api_url": "/api"}})
        st = {"ankete_red": [{"pitanje": "P?", "opcije": ["a", "b"]}]}
        ankete.run(cfg, st, [], None, False)
        self.assertEqual(len(st["ankete_red"]), 1)
        self.assertEqual(st["ankete"], [])


class Televizija(unittest.TestCase):
    def test_isti_period(self):
        sys.path.insert(0, str(ROOT / "tv"))
        self.addCleanup(sys.path.remove, str(ROOT / "tv"))
        import importlib
        tv = importlib.import_module("tisina")
        with mock.patch.object(tv, "FAJL", ROOT / "config" / "portal.yaml"):
            tv._kes.update(t=0.0, p=None)
            self.assertTrue(tv.aktivna(U_TISINI))
            self.assertFalse(tv.aktivna(datetime(2026, 12, 27, 20, 0, tzinfo=BG)))
        with mock.patch.object(tv, "FAJL", Path(tempfile.gettempdir()) / "nema.yaml"):
            tv._kes.update(t=0.0, p=None)
            self.assertFalse(tv.aktivna(U_TISINI))


if __name__ == "__main__":
    unittest.main()
