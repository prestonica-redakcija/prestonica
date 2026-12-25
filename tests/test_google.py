"""Naslov i mapa sajta za Google (25.12.2026).

  python -m unittest tests.test_google
"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import build  # noqa: E402
from engine.util import google_naslov, skrati_naslov  # noqa: E402


class Naslov(unittest.TestCase):
    def test_kratak_ostaje(self):
        self.assertEqual(skrati_naslov("Niš: zahtevi čekaju Komisiju."), "Niš: zahtevi čekaju Komisiju")

    def test_ne_sece_rec_ni_visece_reci(self):
        n = skrati_naslov("Savo Štrbac o slučaju Zec: nije bilo volje da se sudi za zločine nad Srbima u Hrvatskoj")
        self.assertEqual(n, "Savo Štrbac o slučaju Zec: nije bilo volje da se sudi za zločine")

    def test_stari_presecen(self):
        s = "Partizan u Evroligi: Berić ukazuje na problem u napadu posle poraza od"
        self.assertEqual(len(s), 70)
        self.assertEqual(google_naslov({"seo_title": s, "headline": "H"}), "Partizan u Evroligi: Berić ukazuje na problem u napadu posle poraza")

    def test_skracenica_ostaje(self):
        self.assertTrue(skrati_naslov("a" * 60 + " odluka EU " + "b" * 30).endswith("EU"))

    def test_bez_seo_naslova(self):
        self.assertEqual(google_naslov({"headline": "Naslov"}), "Naslov")


class Mapa(unittest.TestCase):
    def test_lastmod_i_licnosti(self):
        cfg = SimpleNamespace(portal={"ime": "P", "domen": "p.rs"}, rubrike={})
        a = {"_url": "vesti/a.html", "headline": "A", "lead": "", "section": "x",
             "published": "2026-12-20T10:00:00+00:00", "updated": "2026-12-21T10:00:00+00:00"}
        with tempfile.TemporaryDirectory() as d:
            build._feeds(cfg, Path(d), [a], ["video/v.html"], ["licnost-n-n.html"])
            s = (Path(d) / "sitemap.xml").read_text()
        self.assertIn("<loc>https://p.rs/vesti/a.html</loc><lastmod>2026-12-21T10:00:00+00:00</lastmod>", s)
        self.assertIn("<url><loc>https://p.rs/licnost-n-n.html</loc></url>", s)
        self.assertIn("<url><loc>https://p.rs/video/v.html</loc></url>", s)


if __name__ == "__main__":
    unittest.main()
