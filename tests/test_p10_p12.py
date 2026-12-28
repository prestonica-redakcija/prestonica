"""Rezervne slike (P10) i tačna osoba na slici uz glavnu vest na naslovnoj (P12), 23.12.2026.

  python -m unittest tests.test_p10_p12
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import build, config, images  # noqa: E402
from engine.util import now_utc  # noqa: E402

THUMB = "https://pbs.twimg.com/amplify_video_thumb/111/img/a.jpg"
FOTO = "https://pbs.twimg.com/media/HaNgU3yXQAACGf0.jpg"
PORTRET = "https://upload.wikimedia.org/vucic.jpg"


def pre(sati):
    return (now_utc() - timedelta(hours=sati)).isoformat()


def vest(naslov, rubrika="politika", osobe=(), mesta=()):
    return {"id": naslov, "kind": "vest", "section": rubrika, "headline": naslov, "lead": "", "tags": [],
            "people": list(osobe), "places": list(mesta), "published": pre(1)}


def objava(ime, x, *slike):
    return {"id": "1", "x": x, "ime": ime, "published": pre(1), "slike": list(slike)}


class Slike(unittest.TestCase):
    def setUp(self):
        self.im = images.Images(config.load(), live=True)
        for n, v in (("_commons_search", []), ("_unsplash", None), ("_pexels", None)):
            mock.patch.object(self.im, n, return_value=v).start()
        mock.patch.object(self.im.medijske, "nadji", return_value=None).start()
        mock.patch.object(images._kv, "proceni", return_value=None).start()
        mock.patch.object(images._fokus, "izmeri", return_value=None).start()
        self.addCleanup(mock.patch.stopall)
        self.im.known["aleksandar vucic"] = {"src": PORTRET, "credit": "x"}
        self.a = vest("Vučić najavio promene u stranci", osobe=["Aleksandar Vučić"])

    def test_slicica_videa_ne_dobija_ime(self):
        self.im.set_xposts([objava("Aleksandar Vučić", "avucic", THUMB)])
        img = self.im.choose(self.a, {})
        self.assertEqual((img["src"], img["osoba"]), (PORTRET, "Aleksandar Vučić"))
        self.assertEqual((self.a["slika_predlog"]["src"], self.a["slika_predlog"]["osoba"]), (THUMB, ""))

    def test_bez_potvrdjenog_portreta_ide_opsta_slika(self):
        self.im.known.clear()
        self.im.portreti.clear()              # ni u banci (P13) nema portreta te osobe
        self.im.set_xposts([objava("Aleksandar Vučić", "avucic", THUMB)])
        img = self.im.choose(self.a, {})
        self.assertTrue(img["local"])
        self.assertFalse(img.get("osoba"))

    def test_ni_fotografija_sa_naloga_ne_dobija_ime(self):
        self.im.set_xposts([objava("Aleksandar Vučić", "avucic", THUMB, FOTO)])
        img = self.im.choose(self.a, {})
        self.assertEqual((img["src"], img["osoba"]), (PORTRET, "Aleksandar Vučić"))
        # fotografija ima prednost nad sličicom videa, i čeka urednika bez imena
        self.assertEqual((self.a["slika_predlog"]["src"], self.a["slika_predlog"]["osoba"]), (FOTO, ""))

    def test_nalog_institucije_iz_naslova(self):
        self.im.set_xposts([objava("CRTA", "CRTArs", FOTO)])
        img = self.im.choose(vest("Crta o izborima: promene su vidljive"), {})
        self.assertEqual((img["src"], img["osoba"]), (FOTO, ""))

    def test_obicna_rec_u_naslovu_nije_nalog(self):
        self.im.set_xposts([objava("Mašina", "MasinaRS", FOTO)])
        a = vest("Kralj Čarls: saosećanje razlikuje ljude od mašina", "svet", osobe=["Čarls Treći"])
        self.assertNotEqual(self.im.choose(a, {})["src"], FOTO)
        a = vest("Kralj Čarls: čovek nije mašina", "svet", osobe=["Čarls Treći"])
        self.assertNotEqual(self.im.choose(a, {})["src"], FOTO)

    def test_urednikova_potvrda_ostaje(self):
        self.a["image"] = {"src": THUMB, "osoba": "Aleksandar Vučić", "izvor_x": True}
        self.assertFalse(self.im.pogresna_osoba(self.a))

    def test_strana_vest_bez_slike_dobija_planetu(self):
        for naslov in ("Pregovori o primirju u Gazi", "Ministarstvo odbrane Irana o ambasadi, država i zastave"):
            self.assertEqual(self.im.choose(vest(naslov, "svet", mesta=["Gaza"]), {})["src"], "foto/svet-planeta.jpg")

    def test_nepoznata_zena_se_ne_bira(self):
        a = vest("Predsednik i lider na konferenciji: izjava, intervju i obraćanje", "svet", mesta=["Pariz"])
        self.assertNotIn("izjava-mediji", self.im.choose(a, {})["src"])

    def test_svaka_rezerva_postoji_u_banci(self):
        u_banci = {f["fajl"] for f in self.im.lib}
        for f in self.im.fallback.values():
            self.assertIn(f, u_banci)
            self.assertTrue((ROOT / "uploads" / "foto" / f).exists(), f)


class Naslovna(unittest.TestCase):
    def test_zakacena_vest_ostaje_i_posle_dva_dana(self):
        v = [{"id": i, "published": pre(h)} for i, h in (("nova", 2), ("zakacena", 70), ("stara", 70))]
        self.assertEqual([a["id"] for a in build.za_naslovnu(v, {"zakacena": "2030"}, 48)], ["nova", "zakacena"])
        self.assertEqual([a["id"] for a in build.za_naslovnu(v, {}, 48)], ["nova"])


if __name__ == "__main__":
    unittest.main()
