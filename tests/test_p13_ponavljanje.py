"""Ista slika se ne ponavlja dok ima druge koja odgovara (P13, Daniel 28.12.2026).

  python -m unittest tests.test_p13_ponavljanje
"""
import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config, images  # noqa: E402

WM = "https://thumb.wikimedia.org/wikipedia/commons/thumb/0/0e/"
P500 = WM + "Aleksandar_Vu%C4%8Di%C4%87_%282024%29.jpg/500px-Aleksandar_Vu%C4%8Di%C4%87_%282024%29.jpg?utm_source=x"
P1280 = WM + "Aleksandar_Vučić_(2024).jpg/1280px-Aleksandar_Vučić_(2024).jpg"


def vest(naslov, osobe=(), oznake=(), rubrika="politika"):
    return {"id": naslov, "kind": "vest", "section": rubrika, "headline": naslov, "lead": "", "tags": list(oznake),
            "people": list(osobe), "places": []}


class Ponavljanje(unittest.TestCase):
    def setUp(self):
        self.im = images.Images(config.load(), live=True)
        for meta in (mock.patch.object(images._kv, "proceni", return_value=None),
                     mock.patch.object(images._fokus, "izmeri", return_value=None),
                     mock.patch.object(self.im.medijske, "nadji", return_value=None),
                     mock.patch.object(self.im, "_commons_search", return_value=[])):
            meta.start()
        self.addCleanup(mock.patch.stopall)
        self.objavljeno = []

    def objavi(self, a):
        """Kao u run.py: slika se bira redom, a svaka vest odmah postaje "skorašnja"."""
        a["image"] = self.im.choose(a, {})
        self.objavljeno.append(a)
        self.im.recent = list(self.objavljeno)
        return a["image"]

    def test_ista_osoba_dobija_sve_svoje_portrete(self):
        n = len(self.im.portreti["aleksandar vucic"])
        self.assertGreaterEqual(n, 2)
        slike = [self.objavi(vest(f"Vučić govorio {i}", ["Aleksandar Vučić"])) for i in range(n)]
        self.assertEqual(len({s["src"] for s in slike}), n)
        for s in slike:
            self.assertEqual((s["osoba"], s["ilustracija"], s["local"]), ("Aleksandar Vučić", False, True))
            self.assertIn("commons.wikimedia.org", s["link"])

    def test_duga_serija_o_istoj_osobi_se_ravnomerno_smenjuje(self):
        c = Counter(self.objavi(vest(f"Vučić govorio {i}", ["Aleksandar Vučić"]))["src"] for i in range(60))
        self.assertLessEqual(max(c.values()) - min(c.values()), 1, c)
        self.assertGreater(len(c), 15)

    def test_portret_nikad_uz_drugu_osobu_ni_po_kljucnim_recima(self):
        portreti = {"foto/" + f["fajl"] for v in self.im.portreti.values() for f in v}
        for a in (vest("Mihailo Vučević o ocu", ["Mihailo Vučević", "Miloš Vučević"]),
                  vest("Vlada Srbije o budžetu", ["Aleksandar Vučić"]), vest("Protest protiv Vučića")):
            for _ in range(8):
                self.assertNotIn(self.objavi(dict(a))["src"], portreti, a["headline"])

    def test_isti_commons_fajl_u_drugoj_velicini(self):
        self.assertEqual(self.im._fajl(P500), self.im._fajl(P1280))
        self.im.known["aleksandar vucic"] = {"src": P500, "credit": "x"}
        self.im.note_used([{**vest("Vučić juče", ["Aleksandar Vučić"]), "image": {"src": P1280}}])
        self.assertNotIn("Vu%C4", self.im.choose(vest("Vučić danas", ["Aleksandar Vučić"]), {})["src"])

    def test_opsta_politika_se_smenjuje(self):
        c = Counter(self.objavi(vest(f"Nešto sasvim deseto {i}"))["src"] for i in range(60))
        self.assertGreaterEqual(len(c), 12)
        self.assertLessEqual(max(c.values()) - min(c.values()), 1, c)

    def test_izbori_u_sportu_nisu_politicki_izbori(self):
        for i in range(6):
            s = self.objavi(vest(f"Predsednik fudbalskog saveza suspendovan {i}", oznake=["fudbalski izbori"], rubrika="sport") | {"places": ["Svilajnac"]})
            self.assertFalse(s["src"].startswith(("foto/izbori-", "foto/skupstina")), s["src"])
        self.assertTrue(self.objavi(vest("Niža izlaznost na predsedničkim izborima"))["src"].startswith("foto/izbori-"))

    def test_vlada_ima_vise_slika(self):
        c = Counter(self.objavi(vest(f"Vlada Srbije usvojila uredbu {i}"))["src"] for i in range(9))
        self.assertGreaterEqual(len(c), 3)
        self.assertLessEqual(max(c.values()), 3)

    def test_strana_vest_ne_dobija_sliku_iz_srbije(self):
        samo = {"foto/" + f["fajl"] for f in self.im.lib if f.get("samo_domace")}
        with mock.patch.object(self.im, "_unsplash", return_value=None), mock.patch.object(self.im, "_pexels", return_value=None):
            for i in range(6):
                self.assertNotIn(self.objavi({**vest(f"Izbori, vlada i skupština {i}", rubrika="svet"), "places": ["Madrid"]})["src"], samo)


if __name__ == "__main__":
    unittest.main()
