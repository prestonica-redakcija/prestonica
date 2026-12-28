"""Pretraga Skupštine: nepotvrđena ili neispravna sednica ne sme na portal, a negacija ne sme da se izgubi bez upozorenja."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "skupstina_pretraga")]

import recnik  # noqa: E402
import sastavi  # noqa: E402
from engine import pretraga_skupstine as ps  # noqa: E402

GOV = {"ana": {"ime": "Ana Anić", "uloga": "poslanik"}, "vise-govornika": {"ime": "Ime nije potvrđeno", "uloga": "", "nep": True}}
SED = {"id": "2026-01-01-proba", "datum": "2026-01-01", "naziv": "Proba", "kratko": "Proba", "yt": "abcdefghijk", "izvor": "nas", "do": 60,
       "potvrdjeno": "2026-01-02", "izjave": [{"g": "ana", "od": 1, "do": 3, "ok": 1, "w": [["Dobar", 0], ["dan.", 0.5]]}]}


class Ucitavanje(unittest.TestCase):
    def _broj(self, **izmena):
        s = {k: v for k, v in (SED | izmena).items() if v is not None}
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "data" / "skupstina-pretraga"
            d.mkdir(parents=True)
            (d / "govornici.json").write_text(json.dumps(GOV), encoding="utf-8")
            (d / "s.json").write_text(json.dumps(s), encoding="utf-8")
            (d / "dobra.json").write_text(json.dumps(SED | {"id": "dobra"}), encoding="utf-8")
            return len(ps.ucitaj(Path(t))[0]) - 1      # dobra sednica uvek ostaje

    def test_potvrda(self):
        self.assertEqual(self._broj(), 1)
        self.assertEqual(self._broj(potvrdjeno=None), 0)
        self.assertEqual(self._broj(potvrdjeno="da"), 0)

    def test_neispravna(self):
        x = SED["izjave"][0]
        self.assertEqual(self._broj(izjave=[x | {"g": "nepoznat"}]), 0)
        self.assertEqual(self._broj(izjave=[x | {"g": "vise-govornika"}]), 0)
        self.assertEqual(self._broj(izjave=[x | {"g": "vise-govornika", "ok": 0}]), 1)
        self.assertEqual(self._broj(yt=""), 0)
        self.assertEqual(self._broj(izjave=[]), 0)

    def test_podaci_u_repou(self):
        sednice, gov = ps.ucitaj(ROOT)
        fajlovi = [f for f in (ROOT / "data" / "skupstina-pretraga").glob("*.json") if f.name != "govornici.json"]
        self.assertEqual(len(sednice), len(fajlovi))
        self.assertEqual(len({s["id"] for s in sednice}), len(sednice))
        for s in sednice:
            vreme = [x["od"] for x in s["izjave"]]
            self.assertEqual(vreme, sorted(vreme), s["id"])
            self.assertLessEqual(s["izjave"][-1]["od"], s["do"], s["id"])


class Sastavljanje(unittest.TestCase):
    def setUp(self):
        self._ok, self._snimi = recnik.ok, recnik.snimi
        recnik.ok, recnik.snimi = (lambda r: "xx" not in r), (lambda: None)

    def tearDown(self):
        recnik.ok, recnik.snimi = self._ok, self._snimi

    def _izjave(self, nas, uzivo, red=None, **s):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            reci = lambda r, p: [{"t": p + w, "s": i * .5, "e": i * .5 + .4} for i, w in enumerate(r.split())]
            (d / "tw-0.jsonl").write_text("\n".join(map(json.dumps, reci(nas, " "))), encoding="utf-8")
            (d / "reci-x.jsonl").write_text(json.dumps({"reci": reci(uzivo, "")}), encoding="utf-8")
            return sastavi.sastavi(d, {"red": red or [[0, "ana"]]} | s, GOV)

    def test_slaganje(self):
        r = "Mi smo danas usvojili ovaj predlog zakona."
        x, = self._izjave(r, r)
        self.assertEqual((x["g"], x["ok"], " ".join(w[0] for w in x["w"])), ("ana", 1, r))

    def test_izgubljena_negacija(self):
        a = "Oni danas nisu usvojili taj predlog zakona o radu i zapošljavanju u ovoj skupštini."
        self.assertEqual(self._izjave(a, a.replace("nisu ", ""))[0]["ok"], 0)

    def test_nepoznata_rec_i_ispravka(self):
        a = "Mi smo danas usvojili ovaj xxqw zakona o radu za sve građane."
        self.assertEqual(self._izjave(a, a)[0]["ok"], 0)
        self.assertEqual(self._izjave(a, a, ispravke=["xxqw > predlog"])[0]["ok"], 1)
        self.assertEqual(self._izjave(a, a, ispravke=["?xxqw > predlog"])[0]["ok"], 0)

    def test_govornici(self):
        r = "Hvala vam lepo gospodine predsedniče dobar dan svima."
        x = self._izjave(r, r, red=[[0, "ana"], [2.5, "vise-govornika"]])
        self.assertEqual([(q["g"], len(q["w"])) for q in x], [("ana", 5), ("vise-govornika", 3)])
        self.assertEqual(x[1]["ok"], 0)
        self.assertEqual(len(self._izjave(r, r, red=[[0, None], [2.5, "ana"]])), 1)


if __name__ == "__main__":
    unittest.main()
