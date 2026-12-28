"""Imena u Videoteci prema spisku ličnosti (28.12.2026: „Sajčić“ umesto „Saičić“, „Barić“ umesto „Barič“).

  python -m unittest tests.test_imena
"""
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tv"))

import imena as IM  # noqa: E402
import videoteka as VT  # noqa: E402

K = yaml.safe_load((ROOT / "config" / "videoteka.yaml").read_text())
I = IM.ucitaj(K, ROOT / "config" / "licnosti.yaml", ROOT / "config" / "oznake.yaml")


class ImenaTest(unittest.TestCase):
    def test_puno_ime_i_padezi(self):
        for lose, dobro in (("obraćanje Radomira Sajčića.", "obraćanje Radomira Saičića."),
                            ("sa Radomirom Sajčićem, akademikom", "sa Radomirom Saičićem, akademikom"),
                            ("RADOMIR SAJČIĆ", "RADOMIR SAIČIĆ"),
                            ("Nenad Balatić i Nenadu Balatiću", "Nenad Baletić i Nenadu Baletiću"),
                            ("Tragedija u Bariću", "Tragedija u Bariču")):
            self.assertEqual(I.tekst(lose), dobro)

    def test_prezime_samo_uz_navedenu_osobu(self):
        self.assertEqual(I.tekst("Govorio je Radomir Sajčić. Sajčić o Skupštini"), "Govorio je Radomir Saičić. Saičić o Skupštini")
        self.assertEqual(I.tekst("Sajčić o Skupštini"), "Sajčić o Skupštini")

    def test_tudja_imena_ostaju(self):
        for t in ("Petar Sajčić i Radomir Saičić", "Ivana Barić, novinarka", "Marko Jurić", "Milenko Jovanović",
                  "Miloš Vučević i Aleksandar Vučić", "Vladimir Orlić. Orlica leti", "mali broj ljudi", "Siniša Mali",
                  "Dragan Đilas, Zdravko Ponoš, Ana Brnabić", "Srbija i Srpska napredna stranka"):
            self.assertEqual(I.tekst(t), t)

    def test_sva_imena_sa_spiska_ostaju_ista(self):
        for n in I.spisak():
            self.assertEqual(I.tekst(n), n)

    def test_meta(self):
        j = I.meta({"tema": "Izlaznost i obraćanje Radomira Sajčića", "opis": "Govorio je o tragediji u Bariću.\nKraj.",
                    "poglavlja": [{"t": 5, "naslov": "Sajčić o Skupštini"}], "tacke": None,
                    "govornici": [{"t": 5, "ime": "Radomir Sajčić", "uloga": "akademik"}],
                    "oznake": ["radomir sajčić", "sajčić", "barić", "izlaznost"]})
        self.assertEqual(j["tema"], "Izlaznost i obraćanje Radomira Saičića")
        self.assertEqual(j["opis"], "Govorio je o tragediji u Bariču.\nKraj.")
        self.assertEqual(j["poglavlja"], [{"t": 5, "naslov": "Saičić o Skupštini"}])
        self.assertEqual(j["govornici"][0]["ime"], "Radomir Saičić")
        self.assertEqual(j["oznake"], ["radomir saičić", "saičić", "barič", "izlaznost"])

    def test_titl_zadrzava_broj_reci(self):
        cues = [{"t": "Sajčić dolazi u Barić", "w": [[0, 1]] * 4}, {"t": "Dobro veče, Radomir Sajčić", "w": [[1, 2]] * 4}]
        VT.ispravi_titl(cues, I)
        self.assertEqual([c["t"] for c in cues], ["Saičić dolazi u Barič", "Dobro veče, Radomir Saičić"])
        self.assertTrue(all(len(c["t"].split()) == len(c["w"]) for c in cues))

    def test_bez_spiska_radi(self):
        prazno = IM.ucitaj({}, Path("/nema"), Path("/nema"))
        self.assertEqual(prazno.tekst("Radomir Sajčić"), "Radomir Sajčić")


if __name__ == "__main__":
    unittest.main()
