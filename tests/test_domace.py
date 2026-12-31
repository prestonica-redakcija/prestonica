"""Izvori slika za domaće vesti i zabranjene slike (P9, 22.12.2026).

  python -m unittest tests.test_domace
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, images  # noqa: E402

KATRINA = "https://images.unsplash.com/photo-1662372597168-09d57440a9e5?w=1600"
STOK = {"src": "https://images.unsplash.com/photo-1", "credit": "Unsplash / x", "ilustracija": True, "local": False}


def vest(naslov, rubrika="drustvo", mesta=(), oznake=(), osobe=(), **k):
    return {"id": naslov, "kind": "vest", "section": rubrika, "headline": naslov, "lead": "", "tags": list(oznake),
            "people": list(osobe), "places": list(mesta), **k}


class Domace(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.im = images.Images(self.cfg, live=True)
        for meta in (mock.patch.object(images._kv, "proceni", return_value=None),
                     mock.patch.object(images._fokus, "izmeri", return_value=None),
                     mock.patch.object(self.im, "_commons_search", return_value=[])):
            meta.start()
            self.addCleanup(meta.stop)
        self.unsplash = mock.patch.object(self.im, "_unsplash", return_value=dict(STOK)).start()
        self.pexels = mock.patch.object(self.im, "_pexels", return_value=None).start()
        self.addCleanup(mock.patch.stopall)

    def test_sta_je_domaca_vest(self):
        d = self.im.pravila.domaca
        self.assertTrue(d(vest("Studentska lista bira mandatara", "politika")))
        self.assertTrue(d(vest("Dačić u Briselu", "politika", ["Brisel"])))
        self.assertTrue(d(vest("Partizan slavio u Milanu", "sport", ["Milano"], ["KK Partizan"])))
        self.assertTrue(d(vest("Novi porez od januara", "ekonomija")))
        self.assertTrue(d(vest("Kurti o severu", "svet", ["Priština", "Kosovo"])))
        self.assertFalse(d(vest("Berza u Njujorku pala", "ekonomija", ["Njujork"])))
        self.assertFalse(d(vest("Klipersi izgubili od Denvera", "sport", ["Denver"])))
        self.assertFalse(d(vest("Poplave u Valensiji", "svet", ["Španija"])))
        self.assertFalse(d(vest("Holivudska zvezda na premijeri", "kultura")))

    def test_domaca_vest_nikad_ne_pita_stok(self):
        strane = self.im.pravila.strane_u_banci
        for rubrika in self.cfg.rubrike:
            for n in range(12):
                img = self.im.choose(vest(f"Nešto sasvim deseto {n}", rubrika, ["Beograd"]), {"foto_upit_en": "people meeting"})
                self.assertTrue(img["local"])
                self.assertNotIn(img["src"].split("/")[-1], strane)
        self.unsplash.assert_not_called()
        self.pexels.assert_not_called()

    def test_strani_stok_iz_banke_ne_ide_uz_domacu(self):
        img = self.im.choose(vest("Budžet i porez: novac, plate i cene u dinarima", "ekonomija", ["Srbija"]), {})
        self.assertNotIn(img["src"].split("/")[-1], self.im.pravila.strane_u_banci)

    def test_prva_iskra_nije_tv_prva(self):
        img = self.im.choose(vest("Eksplozija u Bariču: broj žrtava u fabrici Prva iskra porastao na 20", "hronika", ["Barič"]), {})
        self.assertIn(img["src"], ("foto/vatrogasci-srbija.jpg", "foto/baric-ulica.jpg", "foto/baric-vazduh.jpg"))

    def test_skupstina_nije_skup(self):
        img = self.im.choose(vest("Skupštinski odbor formirao tri pododbora", "politika", ["Beograd"]), {})
        self.assertTrue(img["src"].startswith("foto/skupstina"), img["src"])
        img = self.im.choose(vest("Protestni skup u Nišu", "politika", ["Niš"]), {})
        self.assertIn(img["src"], ("foto/policija-kordon.jpg", "foto/protest-beograd.jpg", "foto/protest-beograd-2.jpg"))

    def test_strana_vest_radi_kao_ranije(self):
        img = self.im.choose(vest("Nešto sasvim deseto", "svet", ["Madrid"]), {"foto_upit_en": "madrid"})
        self.assertEqual(img["src"], STOK["src"])
        img = self.im.choose(vest("Vatrogasci i evakuacija u Valensiji", "svet", ["Španija"]), {"foto_upit_en": "fire"})
        self.assertNotIn("srbija", img["src"])

    def test_iskljuceno_vraca_staro(self):
        self.im.pravila.ukljuceno = False
        self.assertEqual(self.im.choose(vest("Nešto sasvim deseto"), {"foto_upit_en": "x"})["src"], STOK["src"])

    def test_rezerva_se_smenjuje(self):
        slike = {self.im.choose(vest(f"Nešto sasvim deseto {n}", "politika"), {})["src"] for n in range(4)}
        self.assertEqual(len(slike), 4)

    def test_zabranjena(self):
        z = self.im.pravila.zabranjena
        self.assertTrue(z({"src": KATRINA}))
        self.assertTrue(z({"src": "https://images.unsplash.com/photo-1607343163940-63761dbd26b6?ixid=1"}))
        self.assertFalse(z(STOK))
        self.assertFalse(z(None))

    def test_zabranjena_ne_ulazi_ni_uz_stranu_vest(self):
        self.unsplash.return_value = {**STOK, "src": KATRINA}
        img = self.im.choose(vest("Nešto sasvim deseto", "svet", ["Madrid"]), {"foto_upit_en": "house"})
        self.assertNotIn("photo-1662372597168", img["src"])

    def test_unsplash_preskace_zabranjenu(self):
        mock.patch.stopall()
        self.cfg.secrets["unsplash"] = "k"
        rez = [{"urls": {"raw": u}, "links": {"download_location": "https://x"}, "user": {}} for u in
               ("https://images.unsplash.com/photo-1662372597168-09d57440a9e5?a=1", "https://images.unsplash.com/photo-2?a=1")]
        odgovor = mock.Mock()
        odgovor.json.return_value = {"results": rez}
        with mock.patch.object(images.requests, "get", return_value=odgovor):
            self.assertIn("photo-2", images.Images(self.cfg, live=True)._unsplash("house")["src"])

    def test_svi_fajlovi_postoje(self):
        p = self.cfg.slike
        u_banci = {f["fajl"] for f in self.cfg.foto["fotografije"]}
        for f in [x for v in p["rezerva_domace"].values() for x in v] + p["strane_u_banci"]:
            self.assertIn(f, u_banci)
        for f in u_banci:
            self.assertTrue((ROOT / "uploads" / "foto" / f).exists(), f)
        for v in p["rezerva_domace"].values():
            self.assertFalse(set(v) & set(p["strane_u_banci"]))


if __name__ == "__main__":
    unittest.main()
