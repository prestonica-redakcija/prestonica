"""Alat „Kako je glasao tvoj kraj“.   python -m unittest tests.test_kraj"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import kraj  # noqa: E402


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

    def test_traka_se_sama_sklanja(self):
        self.assertTrue(kraj.traka("2026-12-30") and kraj.traka(kraj.TRAKA_DO))
        self.assertFalse(kraj.traka("2027-01-11"))

    def test_gde_stoji_traka(self):
        from jinja2 import Environment, FileSystemLoader
        t = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True).get_template("_kraj_traka.html")
        self.assertIn('href="/kraj.html"', t.render(root="/"))
        for f in ("base.html", "search.html"):
            self.assertEqual((ROOT / "templates" / f).read_text(encoding="utf-8").count('{% include "_kraj_traka.html" %}'), 1)

    def test_bez_podataka(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(kraj.napravi(lambda *a, **k: self.fail("bez podataka nema strane"), Path(d), Path(d)))


if __name__ == "__main__":
    unittest.main()
