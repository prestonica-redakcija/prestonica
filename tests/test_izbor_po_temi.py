"""Izbor slike iz banke po temi: sport po sportu, bez usputnih reči, srodne vesti (31.12.2026).

  python -m unittest tests.test_izbor_po_temi
"""
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, images  # noqa: E402


def vest(naslov, rubrika="sport", mesta=(), oznake=(), uvod=""):
    return {"id": naslov, "kind": "vest", "section": rubrika, "headline": naslov, "lead": uvod, "tags": list(oznake),
            "people": [], "places": list(mesta)}


class IzborPoTemi(unittest.TestCase):
    def setUp(self):
        self.im = images.Images(config.load(), live=False)

    def slika(self, a):
        return self.im.choose(a, {})["src"].split("/")[-1]

    def test_strani_sport_dobija_svoj_sport(self):
        self.assertEqual(self.slika(vest("Mario Ermoso produžio ugovor sa Romom", mesta=["Rim"], oznake=["Serija A", "fudbal"])), "fudbal-stadion.jpg")
        self.assertEqual(self.slika(vest("Barselona menja trenera", mesta=["Barselona"], oznake=["Evroliga", "košarka"])), "kosarka-lopta.jpg")
        self.assertEqual(self.slika(vest("Sabalenka u finalu", mesta=["Majami"], oznake=["WTA"])), "tenis-teren.jpg")
        self.assertEqual(self.slika(vest("Verstapen najbrži", mesta=["Monako"], oznake=["Formula 1"])), "svet-planeta.jpg")

    def test_srpski_fudbaler_u_inostranstvu_je_strana_vest(self):
        a = vest("Veljko Milosavljević blizu povratka u Bornmut", mesta=["Bornmut"], oznake=["Premijer liga", "srpski fudbaleri"])
        self.assertFalse(self.im.pravila.domaca(a))
        self.assertEqual(self.slika(a), "fudbal-stadion.jpg")
        self.assertTrue(self.im.pravila.domaca(vest("Srpski odbojkaši slavili u Poljskoj", mesta=["Lođ"])))

    def test_domaci_sport(self):
        self.assertTrue(self.slika(vest("Crvena zvezda pobedila", mesta=["Beograd"], oznake=["Evroliga"])).startswith("beogradska-arena"))
        for _ in range(3):
            self.assertEqual(self.slika(vest("Partizan traži štopera", mesta=["Beograd"], oznake=["fudbal"])), "stadion-partizana.jpg")
            self.assertEqual(self.slika(vest("Zvezda traži štopera", mesta=["Beograd"], oznake=["fudbal"])), "stadion-zvezda.jpg")

    def test_usputna_rec_ne_bira_sliku(self):
        beograd = {"beograd-dunav.jpg", "beograd-tvrdjava.jpg", "beograd-zgrada.jpg", "beograd-fasada.jpg"}
        self.assertNotIn(self.slika(vest("Zvezda pobedila Baskoniju", uvod="Dva beogradska kluba na polusezoni.", oznake=["Evroliga"])), beograd)
        self.assertTrue(self.slika(vest("Partizan u Beogradu savladao Žalgiris", mesta=["Beograd"], oznake=["Evroliga"])).startswith("beogradska-arena"))
        niska = self.slika(vest("Niš: istraga zbog požara na bedemu Niške tvrđave", "drustvo", ["Niš"], uvod="Gori bedem Niške tvrđave."))
        self.assertIn(niska, {"niska-tvrdjava.jpg", "vatrogasci-srbija.jpg"})

    def test_srodne_vesti_o_baricu_ostaju_na_temi(self):
        baric = {"vatrogasci-srbija.jpg", "baric-ulica.jpg", "baric-vazduh.jpg"}
        ranije, vidjene = [], set()
        for i in range(9):
            a = vest(f"Barič: nove mere posle eksplozije {i}", "drustvo", ["Barič"], ["Barič", "eksplozija", "Prva iskra"])
            a["image"] = self.im.choose(a, {})
            vidjene.add(a["image"]["src"].split("/")[-1])
            ranije.append(a)
            self.im.recent = list(ranije)
        self.assertEqual(vidjene, baric)

    def test_slike_iz_podesavanja_postoje(self):
        u_banci = {f["fajl"] for f in self.im.lib}
        p = self.im.pravila
        for f in [f for v in p.rezerva_sport.values() for k in ("domace", "strane") for f in v.get(k, [])] + list(p.klub_slike):
            self.assertIn(f, u_banci)
        for v in p.rezerva_sport.values():
            self.assertFalse(set(v.get("domace", [])) & p.strane_u_banci)


if __name__ == "__main__":
    unittest.main()
