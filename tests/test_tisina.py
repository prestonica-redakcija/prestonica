"""Izborna tišina (Daniel, 23.12.2026).

  python -m unittest tests.test_tisina
"""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import ankete, tisina  # noqa: E402

BG = ZoneInfo("Europe/Belgrade")
# Period se čita iz config/portal.yaml: kad se za sledeće izbore promene datumi, ovaj test se ne menja
OD, DO = tisina._vreme("od"), tisina._vreme("do")
MIN = timedelta(minutes=1)
U_TISINI = OD + timedelta(hours=12)


def sat(t):
    return mock.patch.object(tisina, "now_utc", return_value=t)


def vest(naslov, uvod="", telo=(), rubrika="politika", kad=(OD + timedelta(hours=9)).isoformat()):
    return {"headline": naslov, "lead": uvod, "body": list(telo), "section": rubrika, "published": kad}


class Period(unittest.TestCase):
    def test_granice(self):
        self.assertFalse(tisina.aktivna(OD - timedelta(hours=1)))
        self.assertTrue(tisina.aktivna(OD))
        self.assertTrue(tisina.aktivna(DO - MIN))
        self.assertFalse(tisina.aktivna(DO))

    def test_ponovno_glasanje_10_januar(self):
        # Daniel, 1.1.2027: ponovno glasanje na 11 mesta, biračka mesta se zatvaraju 10.1. u 20:00
        self.assertEqual(DO, datetime(2027, 1, 10, 20, 0, tzinfo=BG))
        self.assertTrue(tisina.aktivna(datetime(2027, 1, 10, 0, 0, tzinfo=BG)))

    def test_van_perioda_nista_ne_blokira(self):
        with sat(OD - timedelta(days=1, hours=12)):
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
        with sat(DO):
            self.assertEqual(tisina.skupstina_prikaz(snimak), snimak)

    def test_stara_vest_se_sklanja(self):
        self.assertTrue(tisina.skloni_sa_naslovne(vest("Karić u Vranju", kad=(OD - timedelta(hours=6)).isoformat())))
        self.assertFalse(tisina.skloni_sa_naslovne(vest("Karić u Vranju", kad=(OD - timedelta(days=24)).isoformat())))

    def test_obecanja_kandidata_su_sklonjena(self):
        from jinja2 import DictLoader, Environment
        from engine import obecanja
        baza = "{% block desc %}{% endblock %}{% block podnav %}{% endblock %}{% block main %}{% endblock %}"
        t = Environment(loader=DictLoader({"base.html": baza, "o": (ROOT / "templates" / "obecanja.html").read_text(encoding="utf-8")}))
        ob = obecanja.ucitaj()
        self.assertNotIn("Saičić", t.get_template("o").render(ob=ob, root="", tisina=True))
        self.assertIn("Saičić", t.get_template("o").render(ob=ob, root="", tisina=False))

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
            self.assertFalse(tv.aktivna(DO))
        with mock.patch.object(tv, "FAJL", Path(tempfile.gettempdir()) / "nema.yaml"):
            tv._kes.update(t=0.0, p=None)
            self.assertFalse(tv.aktivna(U_TISINI))


if __name__ == "__main__":
    unittest.main()
