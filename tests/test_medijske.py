"""Fotografija događaja iz drugih medija (22.12.2026): samo sa tog događaja, uz potpis, bez agencija.

  python -m unittest tests.test_medijske
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, images, medijske  # noqa: E402

DA = {"prikazuje_dogadjaj": True, "logo_ili_snimak_ekrana": False, "osetljivo": False, "lice_u_prvom_planu": False}
SRC = "https://portal.rs/media/2026/12/22/pozar_blokovi.width-1200.webp"


def strana(potpis="Foto: Petar Petrović", src=SRC):
    return (f'<html><head><meta property="og:image" content="{src}"></head><body><img src="/x/pozar_blokovi.width-800.webp" '
            f'alt="Požar u blokovima"><figcaption>{potpis}</figcaption><h1>Naslov</h1></body></html>')


def vest(naslov="Požar na Novom Beogradu", osobe=(), izvor="Portal", **k):
    return {"id": naslov, "kind": "vest", "section": "hronika", "headline": naslov, "lead": "", "tags": [], "places": ["Beograd"],
            "people": list(osobe), "published": "2026-12-22T12:00:00+00:00",
            "sources": [{"name": izvor, "url": "https://portal.rs/vest"}], **k}


class Medijske(unittest.TestCase):
    def setUp(self):
        self.addCleanup(mock.patch.stopall)
        self.html = strana()
        mock.patch.object(medijske.fetch, "allowed", return_value=True).start()
        self.get = mock.patch.object(medijske.fetch, "_get", side_effect=lambda *a, **k: mock.Mock(
            status_code=200, content=self.html.encode())).start()
        mock.patch.object(medijske.kvalitet, "_preuzmi", side_effect=lambda u: Image.new("RGB", (1200, 800))).start()
        mock.patch.object(medijske.kvalitet, "proveri_sliku", return_value={"ok": True}).start()
        self.oko = mock.Mock(return_value=dict(DA))
        self.m = medijske.Medijske(config.load().slike, self.oko)

    def nadji(self, a=None, kes=None):
        return self.m.nadji(a or vest(), set(), {} if kes is None else kes)

    def test_potpis_autora_i_portala(self):
        img = self.nadji()
        self.assertEqual(img["credit"], "Foto: Petar Petrović / Portal")
        self.assertEqual(img["link"], "https://portal.rs/vest")
        self.assertFalse(img["ilustracija"])

    def test_agencije_stok_i_kadrovi_ne(self):
        for p in ("Foto: Tanjug/Miloš", "Foto: Beta/Saša", "R.Z./ATAImages", "Foto FoNet Sofija", "Foto: Shutterstock",
                  "Foto: AP Photo/X", "Foto: Printscreen/Instagram/192.rs", "Foto: Kurir, ilustracija", "Foto: AI generated"):
            self.html = strana(p)
            self.assertIsNone(self.nadji(), p)
        self.oko.assert_not_called()

    def test_kratka_rec_ne_odbija_prezime(self):
        self.html = strana("Foto: M. Atanacković/Apelacioni sud")
        self.assertIsNotNone(self.nadji())

    def test_bez_potpisa_ne(self):
        self.html = strana("")
        self.assertIsNone(self.nadji())

    def test_agencijski_izvor_se_ne_otvara(self):
        self.assertIsNone(self.nadji(vest(izvor="Tanjug")))
        self.get.assert_not_called()

    def test_arhivska_fotografija_ne(self):
        for src in (SRC.replace("2026/12/22", "2025/08/01"), SRC.replace("pozar_blokovi", "pozar_blokovi_29092026"),
                    SRC.replace("pozar_blokovi", "1762941237_pozar_blokovi"), SRC.replace("2026/12/22/", "")):
            self.html = strana(src=src).replace("/x/pozar_blokovi", "/x/" + src.rsplit("/", 1)[1].split(".")[0])
            self.assertIsNone(self.nadji(), src)
        self.oko.assert_not_called()

    def test_model_odbija_ili_ne_odgovara(self):
        for v in (None, {}, {**DA, "prikazuje_dogadjaj": False}, {**DA, "logo_ili_snimak_ekrana": True}, {**DA, "osetljivo": True}):
            self.oko.return_value = v
            self.assertIsNone(self.nadji(), v)

    def test_lice_samo_glavne_osobe_po_potpisu(self):
        self.oko.return_value = {**DA, "lice_u_prvom_planu": True}
        a = vest("Šoškić: vlada brzo", ["Dejan Šoškić"])
        self.assertIsNone(self.nadji(a))
        self.html = strana("Dejan Šoškić Foto: Petar Petrović")
        self.assertEqual(self.nadji(a)["osoba"], "Dejan Šoškić")

    def test_granice_i_pamcenje(self):
        kes = {}
        self.nadji(kes=kes)
        self.nadji(kes=kes)
        self.assertEqual((self.get.call_count, self.oko.call_count), (1, 1))
        self.m.pogleda = 0
        self.assertIsNone(self.nadji())

    def test_iskljucivanje_i_bez_modela(self):
        self.m.oko = None
        self.assertIsNone(self.nadji())
        self.assertIsNone(medijske.Medijske({"medijske": {"ukljuceno": False}}, self.oko).nadji(vest(), set(), {}))

    def test_strana_vest_ne_trazi(self):
        im = images.Images(config.load(), live=True)
        with mock.patch.object(im.medijske, "nadji") as n, mock.patch.object(im, "_unsplash", return_value=None), \
                mock.patch.object(im, "_pexels", return_value=None), mock.patch.object(im, "_commons_search", return_value=[]), \
                mock.patch.object(images._kv, "proceni", return_value=None), mock.patch.object(images._fokus, "izmeri", return_value=None):
            im.choose(vest("Izbori u Francuskoj", section="svet", places=["Pariz"]), {})
            n.assert_not_called()


if __name__ == "__main__":
    unittest.main()
