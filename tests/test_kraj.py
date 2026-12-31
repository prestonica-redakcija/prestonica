"""Alat „Kako je glasao tvoj kraj“.   python -m unittest tests.test_kraj"""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import kraj  # noqa: E402
from engine.util import now_utc, slugify  # noqa: E402


def vest(naslov, sati, vaznost=6, slika=None, **k):
    s = slugify(naslov)
    return {"headline": naslov, "published": (now_utc() - timedelta(hours=sati)).isoformat(), "importance": vaznost, "section": "politika",
            "kind": "vest", "image": slika or {"src": f"foto/{s}.jpg", "local": True}, "_url": f"vesti/{s}.html", **k}


class Kraj(unittest.TestCase):
    def kopija(self, d: str) -> Path:
        shutil.copytree(ROOT / "data" / "kraj", Path(d) / "data" / "kraj")
        shutil.copytree(ROOT / "static" / "brand", Path(d) / "static" / "brand")
        for ext in ("css", "js"):
            shutil.copyfile(ROOT / "static" / f"kraj.{ext}", Path(d) / "static" / f"kraj.{ext}")
        return Path(d)

    def izmeni(self, r: Path, f) -> None:
        """Menja prvo mesto sa glasovima u prvoj opštini."""
        z = json.loads((r / "data" / "kraj" / "zbir.json").read_text(encoding="utf-8"))
        p = r / "data" / "kraj" / "o" / f"{z['j'][0]['id']}.json"
        o = json.loads(p.read_text(encoding="utf-8"))
        f(o, next(b for b in o["b"] if b[5] and b[14] == 0))
        p.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")

    def test_podaci(self):
        z = kraj.ucitaj(ROOT)
        self.assertEqual(z["m"], 8307)
        self.assertLessEqual(z["srb"]["s"] + z["srb"]["d"] + z["srb"]["k"], z["srb"]["gl"])

    def test_tajnost(self):
        def malo(o, b):
            b[5:10] = [6, 0, 4, 1, 1]

        def svi(o, b):
            b[5:10] = [40, 0, 40, 0, 0]
        for izmena in (malo, svi):
            with tempfile.TemporaryDirectory() as d:
                r = self.kopija(d)
                self.izmeni(r, izmena)
                with self.assertRaises(ValueError):
                    kraj.ucitaj(r)
                self.assertFalse(kraj.ispravno(r))

    def test_nedostaje_mesto(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.kopija(d)
            self.izmeni(r, lambda o, b: o["b"].remove(b))
            with self.assertRaises(ValueError):
                kraj.ucitaj(r)

    def test_strana(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o:
            r, dobijeno = self.kopija(d), {}
            self.assertTrue(kraj.napravi(lambda t, p, **k: dobijeno.update(k, strana=p), Path(o), r))
            self.assertEqual(dobijeno["strana"], "kraj.html")
            baza = Path(o) / dobijeno["kraj_baza"]
            self.assertTrue((baza / "zbir.json").exists() and (baza / "mesta.json").exists())
            self.assertEqual(len(list((baza / "o").glob("*.json"))), len(json.loads((baza / "zbir.json").read_text(encoding="utf-8"))["j"]))
            self.assertTrue((Path(o) / dobijeno["kraj_css"]).exists() and (Path(o) / dobijeno["kraj_js"]).exists())

    def test_ponovno_glasanje(self):
        """Na spisku su samo mesta za koja RIK nema rezultat. Kad ga objavi, spisak mora da nestane iz podataka."""
        z = json.loads((ROOT / "data" / "kraj" / "zbir.json").read_text(encoding="utf-8"))
        for op, broj, mesto in z.get("pon", {}).get("m", []):
            o = json.loads((ROOT / "data" / "kraj" / "o" / f"{op}.json").read_text(encoding="utf-8"))
            b = next(b for b in o["b"] if b[0] == broj)
            self.assertIsNone(b[5], f"{op} {broj} ima rezultat")
            self.assertIn(mesto, b[2:4])
        self.assertIn('id="kg-ponovo"', (ROOT / "templates" / "kraj.html").read_text(encoding="utf-8"))

    def test_traka_se_sama_sklanja(self):
        self.assertTrue(kraj.traka("2026-12-30") and kraj.traka(kraj.TRAKA_DO))
        self.assertFalse(kraj.traka("2027-01-11"))

    def test_gde_stoji_traka(self):
        from jinja2 import Environment, FileSystemLoader
        t = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True).get_template("_kraj_traka.html")
        self.assertIn('href="/kraj.html"', t.render(root="/"))
        for f in ("base.html", "search.html"):
            self.assertEqual((ROOT / "templates" / f).read_text(encoding="utf-8").count('{% include "_kraj_traka.html" %}'), 1)

    def test_tri_vesti_o_izborima(self):
        naslov, t = kraj.vesti([
            vest("Vlada usvojila uredbu o finansiranju", 1, 9),                                 # nije o izborima
            vest("RIK: Saičić osvojio 84 odsto glasova na predsedničkim izborima", 3, 9),
            vest("Predsednički izbori: Saičić osvojio 84 odsto glasova", 2, 9),                 # ista priča
            vest("Predsednik Mađarske čestitao na predsedničkim izborima", 1, 7),               # čestitka ide posle izlaznosti
            vest("Novi Pazar: izlaznost nešto preko 16 odsto", 5, 6),
            vest("Dačić: birači su poslali jasnu poruku", 4, 5, {"src": "foto/novi-pazar-izlaznost-nesto-preko-16-odsto.jpg", "local": True}),   # ista slika
            vest("Karić: birači traže mir", 1, 9, {"src": "https://primer.rs/a.png", "kvalitet": None}),                 # neproverena slika
            vest("Samo u Kosjeriću izlaznost preko polovine", 60, 8, prepisano=now_utc().isoformat()),                   # osvežena
            vest("Posmatrači: birački spisak mora da se sredi", kraj.VESTI_SATI + 1, 10),       # stara
            vest("Zvezda: izlaznost na utakmici rekordna", 1, 9, section="sport"),
        ])
        self.assertEqual(naslov, "Vesti o izborima")
        self.assertEqual([a["headline"].split(":")[0] for a in t], ["RIK", "Samo u Kosjeriću izlaznost preko polovine", "Novi Pazar"])

    def test_vesti_kad_izbori_prodju(self):
        pol = [vest("Vlada usvojila uredbu o finansiranju", 1), vest("Skupština bira odbore u petak", 2), vest("Šoškić čita ekspoze", 3)]
        self.assertEqual(kraj.vesti([*pol, vest("RIK objavio rezultate", 200, 10)]), ("Vesti iz politike", pol))
        self.assertEqual(kraj.vesti(pol[:2]), ("", []))
        strana = vest("Klub poslanika dobio novo ime", 4, slika={"src": "https://primer.rs/b.jpg", "kvalitet": {"ok": True}})
        self.assertEqual(kraj.vesti([*pol[:2], strana])[1], [*pol[:2], strana])

    def test_uspravna_slika_pokazuje_celu_glavu(self):
        """Uspravna fotografija se seče ispod glave, isto kao u ostatku sajta (static/app.js, KADAR)."""
        app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn(".kg-vs", app.split('var SEL2 = "')[1].split('"')[0].split(","))
        self.assertIn('class="kg-vs', (ROOT / "templates" / "kraj.html").read_text(encoding="utf-8"))

    def test_greska_u_vestima_ne_sklanja_alat(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o:
            dobijeno = {}
            self.assertTrue(kraj.napravi(lambda t, p, **k: dobijeno.update(k), Path(o), self.kopija(d), [{"section": "politika", "kind": "vest"}]))
            self.assertEqual(dobijeno["kraj_vesti"], [])

    def test_bez_podataka(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(kraj.napravi(lambda *a, **k: self.fail("bez podataka nema strane"), Path(d), Path(d)))


if __name__ == "__main__":
    unittest.main()
