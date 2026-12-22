"""Izvori, zaštita glavne vesti, spajanje duplih vesti i preusmerenja (P7 i P5, 21.12.2026).

  python -m unittest tests.test_kopije
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import cluster, kopije, uskladi  # noqa: E402
from engine.util import now_utc  # noqa: E402

CFG = SimpleNamespace(limiti={"max_izvora_po_vesti": 60}, portal={})


def izvor(i):
    return {"name": f"Medij {i}", "url": f"https://medij.rs/{i}", "title": f"Naslov {i}", "spektar": "centar"}


def vest(i, naslov, uvod="", telo="", sati=1.0, izvora=1, **k):
    src = [izvor(f"{i}-{n}") for n in range(izvora)]
    return {"id": i, "slug": i, "kind": "vest", "section": "drustvo", "headline": naslov, "lead": uvod, "body": [telo], "tags": [],
            "published": (now_utc() - timedelta(hours=sati)).isoformat(), "updated": "", "sources": src,
            "source_titles": [s["title"] for s in src], "hidden": False, **k}


MOSTAR = ("Poplave u Mostaru posle obilnih kiša, zatvoren prilaz gradu kod naselja Zalik", "Voda je zatvorila magistralu M-17 kod Zalika.",
          "Neretva se izlila posle obilnih kiša, a policija preusmerava vozila.")
MOSTAR2 = ("Poplave u Mostaru: voda zatvorila prilaz gradu kod Zalika", "Obilne kiše zatvorile su magistralu M-17 kod naselja Zalik.",
           "Neretva se izlila, a policija preusmerava vozila na obilaznicu.")
DRUGE = [vest(f"d{n}", t, sati=30) for n, t in enumerate(["Dolar oslabio prema evru", "Teniseri putuju u Adelejd", "Nova bolnica u Kruševcu",
                                                       "Cena struje od januara", "Izložba slika u Somboru", "Sneg na planinama od petka"])]


class Izvori(unittest.TestCase):
    def test_granica(self):
        a = vest("a", "Naslov", izvora=58)
        self.assertEqual(kopije.dodaj_izvore(a, [izvor(n) for n in range(10)], 60), 2)
        self.assertEqual(len(a["sources"]), 60)
        self.assertEqual(len(a["source_titles"]), 60)
        self.assertEqual(kopije.dodaj_izvore(a, [izvor(99)], 60), 0)

    def test_visak_se_cuva(self):
        a = vest("a", "Naslov", izvora=312)
        svi = {s["url"] for s in a["sources"]}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(kopije.skrati_izvore(a, 60, Path(d)), 252)
            arhiva = {s["url"] for s in json.loads((Path(d) / "a.json").read_text())}
        self.assertEqual(len(a["sources"]), 60)
        self.assertEqual({s["url"] for s in a["sources"]} | arhiva, svi)

    def test_korisceni_izvori_su_navedeni(self):
        a = vest("a", "Naslov", izvora=60)
        kopije.upisi_koriscene(a, [izvor("nov")], 60)
        self.assertEqual(len(a["sources"]), 60)
        self.assertEqual(a["sources"][-1]["url"], "https://medij.rs/nov")
        self.assertEqual(a["sources"][0]["url"], "https://medij.rs/a-0")

    def test_puna_vest_ne_guta_tudje(self):
        a = vest("a", "Uhapšen Miloš Vučević u Novom Sadu", izvora=60)
        a["source_titles"][5] = "Dinar ojačao prema evru posle odluke Narodne banke"
        c = {"stems": cluster.stems("Dinar ojačao prema evru, Narodna banka")}
        self.assertIsNotNone(cluster.match_existing(c, [a]))
        self.assertIsNone(cluster.match_existing(c, [a], najvise_izvora=60))

    def test_zakljucavanje(self):
        a, b = vest("a", "X"), vest("b", "Y", zakljucano=False)
        kopije.zakljucaj_glavne({"pins": {"a": "2030", "b": "2030"}}, [a, b], lambda x: None)
        self.assertTrue(a["zakljucano"])
        self.assertFalse(b["zakljucano"])


class Spajanje(unittest.TestCase):
    def spoji(self, vesti, state=None):
        sacuvane = []
        n = kopije.spoji(vesti + DRUGE, state or {}, CFG, sacuvane.append)
        return n, sacuvane

    def test_duple_se_spajaju(self):
        a, b = vest("a", *MOSTAR, izvora=3), vest("b", *MOSTAR2, izvora=1, video_id="abc")
        st = {"x": {"posts": [{"vest": "b"}]}, "x_objave": {"objavljeno": ["b"]}}
        n, _ = self.spoji([a, b], st)
        self.assertEqual(n, 1)
        self.assertTrue(b["hidden"])
        self.assertEqual(b["spojeno_u"], "a")
        self.assertEqual((a["hidden"], len(a["sources"]), a["video_id"]), (False, 4, "abc"))
        self.assertEqual(a["headline"], MOSTAR[0])
        self.assertEqual(st["x"]["posts"][0]["vest"], "a")
        self.assertIn("a", st["x_objave"]["objavljeno"])

    def test_zakacena_uvek_ostaje(self):
        a, b = vest("a", *MOSTAR, izvora=9), vest("b", *MOSTAR2)
        self.spoji([a, b], {"pins": {"b": "2030"}})
        self.assertTrue(a["hidden"])
        self.assertFalse(b["hidden"])

    def test_vracena_se_ne_spaja_opet(self):
        a, b = vest("a", *MOSTAR, izvora=3), vest("b", *MOSTAR2, spojeno_u="a")
        self.assertEqual(self.spoji([a, b])[0], 0)

    def test_razliciti_rezultati(self):
        a = vest("a", "Zvezda savladala Partizan 80:71 u Areni", "Isti uvod o derbiju.", "Isto telo teksta.", section="sport")
        b = vest("b", "Zvezda savladala Partizan 92:85 u Areni", "Isti uvod o derbiju.", "Isto telo teksta.", section="sport")
        c = vest("c", "Zvezda i Partizan igraju derbi u Areni", "Isti uvod o derbiju.", "Isto telo teksta.", section="sport")
        self.assertEqual(self.spoji([a, b])[0], 0)
        self.assertEqual(self.spoji([a, c])[0], 0)


class Preusmerenja(unittest.TestCase):
    def test_lanac_i_krug(self):
        a, b, c = vest("a", "A"), vest("b", "B", hidden=True, spojeno_u="a"), vest("c", "C", hidden=True, spojeno_u="b")
        by = {x["id"]: x for x in (a, b, c)}
        self.assertIs(kopije.odrediste(c, by), a)
        a.update(hidden=True, spojeno_u="c")
        self.assertIsNone(kopije.odrediste(c, by))
        a.pop("spojeno_u")
        self.assertIsNone(kopije.odrediste(c, by))

    def test_urednikova_kopija_dobija_pravu_vest(self):
        a, b, x = vest("a", *MOSTAR), vest("b", *MOSTAR2, hidden=True), vest("x", "Sasvim druga tema o vinogradima", hidden=True, sati=40)
        kopije.povezi_sakrivene([a, b, x] + DRUGE, lambda q: None)
        self.assertEqual(b["spojeno_u"], "a")
        self.assertNotIn("spojeno_u", x)
        self.assertTrue(x["spojeno_trazeno"])


class Uskladjivanje(unittest.TestCase):
    def test_urednik_ima_prednost(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=r, check=True, capture_output=True)  # noqa: E731
            (r / "data/articles").mkdir(parents=True)

            def pisi(i, naslov):
                (r / f"data/articles/{i}.json").write_text(json.dumps({"id": i, "headline": naslov}))

            def stanje(**k):
                (r / "data/state.json").write_text(json.dumps(k, indent=1))
            g("init", "-q", "-b", "main")
            pisi("a", "staro"); pisi("b", "staro"); stanje(pins={}, runs=[1])
            g("add", "."); g("commit", "-qm", "0")
            g("checkout", "-qb", "urednik")
            pisi("a", "urednik"); stanje(pins={"a": "2030"}, runs=[1])
            g("commit", "-qam", "1")
            g("checkout", "-q", "main")
            pisi("a", "motor"); pisi("b", "motor"); stanje(pins={}, runs=[1, 2])
            uskladi.uskladi(r, "urednik")
            h = lambda i: json.loads((r / f"data/articles/{i}.json").read_text())["headline"]  # noqa: E731
            self.assertEqual((h("a"), h("b")), ("urednik", "motor"))
            self.assertEqual(json.loads((r / "data/state.json").read_text()), {"pins": {"a": "2030"}, "runs": [1, 2]})


if __name__ == "__main__":
    unittest.main()
