"""X prenosi bez klika (tv/x_uzivo.py).

  python -m unittest tests.test_x_uzivo
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.update(PODACI=tempfile.mkdtemp(), X_STREAM_KEY="proba", X_NACIN="sednice", X_API_KEY="k", X_API_SECRET="s",
                  X_ACCESS_TOKEN="t", X_ACCESS_SECRET="ts")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tv"))
import x_prenos  # noqa: E402
import x_uzivo as X  # noqa: E402

ODBOR = {"id": "skupstina-nsOdbor1-1", "fajl": "nsOdbor1", "kratko": "Narodna skupština",
         "naslov": "Odbor za pravosuđe, državnu upravu i lokalnu samoupravu"}
DRUGI = {**ODBOR, "id": "skupstina-nsOdbor2-1", "fajl": "nsOdbor2", "naslov": "Odbor za dijasporu"}


class LazniX:
    def __init__(self):
        self.p, self.pozivi, self.greska = {}, [], None

    def __call__(self, metod, put, telo=None):
        self.pozivi.append((metod, put, telo))
        if put == "sources":
            return [{"id": f"i{m}", "name": n} for m, n in X.IZVORI.items()]
        if self.greska and metod == "POST":
            raise X.XGreska(self.greska, "odbijeno")
        if metod == "POST":
            for b in self.p.values():
                if b["source_id"] == telo["source_id"] and b["state"] == "RUNNING":
                    return dict(b)
            b = {**telo, "id": f"b{len(self.p) + 1}", "state": "RUNNING"}
            self.p[b["id"]] = b
            return dict(b)
        b = self.p[put.split("/")[1]]
        if put.endswith("/state"):
            b["state"] = "ENDED"
        elif metod == "PUT":
            b.update(telo)
        return dict(b)

    def uzivo(self):
        return {b["source_id"]: b["title"] for b in self.p.values() if b["state"] == "RUNNING"}


class Prenosi(unittest.TestCase):
    def setUp(self):
        X.STANJE.unlink(missing_ok=True)
        self.x, self.t, self.poruke, self.tisina = LazniX(), 1e9, [], False
        for p in (mock.patch.object(X, "api", self.x), mock.patch.object(X.time, "time", lambda: self.t),
                  mock.patch.object(X.IT, "aktivna", lambda: self.tisina),
                  mock.patch.object(x_prenos.XPrenos, "_pokreni", lambda s, i: None)):
            p.start()
            self.addCleanup(p.stop)
        self.novi()

    def novi(self):
        self.xu = X.XUzivo(lambda *a: self.poruke.append(a))
        self.xp = x_prenos.XPrenos(self.xu)

    def krugovi(self, uz, sekundi=60):
        for _ in range(sekundi // 20):
            self.xp.korak(uz)
            self.xu.krug()
            self.t += 20

    def test_sednica_krece_i_zavrsava_se_sama(self):
        self.krugovi(ODBOR)
        self.assertEqual(self.x.uzivo(), {"i1": X.naziv(ODBOR)})
        self.krugovi(None, 300)
        self.assertEqual(len(self.x.uzivo()), 1)       # kratak prekid ne završava
        self.krugovi(None, 400)
        self.assertEqual(self.x.uzivo(), {})
        self.assertEqual(len(self.x.p), 1)

    def test_drugi_odbor_dobija_svoj_prenos(self):
        self.krugovi(ODBOR)
        self.krugovi(DRUGI)
        self.assertEqual(self.x.uzivo(), {"i1": "UŽIVO: Odbor za dijasporu | Skupština Srbije"})
        self.assertEqual(len(self.x.p), 2)

    def test_tri_istovremeno(self):
        self.xu.postavi(2, "a", "A")
        self.xu.postavi(3, "b", "B")
        self.krugovi(ODBOR)
        self.assertEqual(set(self.x.uzivo()), {"i1", "i2", "i3"})
        self.xu.skloni(2)
        self.xu.krug()
        self.assertEqual(set(self.x.uzivo()), {"i1", "i3"})

    def test_preuzima_rucno_pokrenut(self):
        self.x.p["rucni"] = {"id": "rucni", "source_id": "i1", "state": "RUNNING", "title": "Stari naziv"}
        self.krugovi(ODBOR, 100)
        self.assertEqual(self.x.uzivo(), {"i1": X.naziv(ODBOR)})
        self.assertEqual(len(self.x.p), 1)

    def test_restart_rezije_ne_pravi_nov_prenos(self):
        self.krugovi(ODBOR)
        self.novi()
        self.krugovi(None, 60)
        self.krugovi({**ODBOR, "id": "skupstina-nsOdbor1-2"})
        self.assertEqual((len(self.x.p), len(self.x.uzivo())), (1, 1))

    def test_rucno_zavrsen_se_ne_pokrece_ponovo(self):
        self.krugovi(ODBOR)
        self.x.p["b1"]["state"] = "ENDED"
        self.krugovi(ODBOR, 900)
        self.assertEqual(len(self.x.p), 1)

    def test_prekid_na_x_nastavlja_bez_nove_objave_i_ima_granicu(self):
        for _ in range(8):
            self.krugovi(ODBOR, 400)
            for b in self.x.p.values():
                b["state"] = "TIMED_OUT"
        self.assertEqual([b["should_not_tweet"] for b in self.x.p.values()], [False, True, True, True])

    def test_odbijeno_javlja_naziv_jednom(self):
        self.x.greska = 403
        self.krugovi(ODBOR, 900)
        self.assertEqual(sum(p[0] == "POST" for p in self.x.pozivi), 1)
        self.assertEqual(len(self.poruke), 1)
        self.assertIn(X.naziv(ODBOR), self.poruke[0][1])

    def test_izborna_tisina(self):
        self.krugovi(ODBOR)
        self.tisina = True
        self.krugovi(ODBOR)
        self.assertEqual(self.x.uzivo(), {})
        self.krugovi(DRUGI)
        self.assertEqual(len(self.x.p), 1)

    def test_stalni_prenos(self):
        with mock.patch.object(x_prenos, "UVEK", True):
            self.krugovi(None)
            self.assertEqual(self.x.uzivo(), {"i1": X.STALNI_NAZIV})
            self.krugovi(ODBOR)
            self.assertEqual(self.x.uzivo(), {"i1": X.naziv(ODBOR)})
            self.t += X.OBNOVA
            self.krugovi(None)
            self.assertEqual((self.x.uzivo(), len(self.x.p)), ({"i1": X.STALNI_NAZIV}, 2))

    def test_naziv(self):
        self.assertEqual(X.naziv(ODBOR), "UŽIVO: Odbor za pravosuđe, državnu upravu i lokalnu samoupravu | Skupština Srbije")
        for n in ("Трећа седница Одбора за правосуђе, државну управу и локалну самоуправу у четвртак, 24. децембра 2026.",
                  "Prva vanredna sednica Odbora za pravosuđe, državnu upravu i lokalnu samoupravu, 24.12.2026. u 12:30 časova"):
            self.assertEqual(X.naziv({**ODBOR, "naslov": n}), X.naziv(ODBOR))
        self.assertEqual(X.naziv({**ODBOR, "naslov": "Konferencija za medije, Aleksandra Ilić"}),
                         "UŽIVO: Konferencija za medije, Aleksandra Ilić | Skupština Srbije")
        self.assertEqual(X.naziv({**ODBOR, "naslov": "Џ и Љубав за Њ"}), "UŽIVO: Dž i Ljubav za Nj | Skupština Srbije")
        self.assertLessEqual(len(X.naziv({**ODBOR, "naslov": "Odbor za " + "veoma dug naziv " * 12})), 100)

    def test_potpis_kao_requests_oauthlib(self):
        try:
            from oauthlib.oauth1 import Client
        except ImportError:
            self.skipTest("nema oauthlib")
        k = ("k", "s&/", "t-1", "ts+")
        _, z, _ = Client(*k, nonce="abc", timestamp="123").sign(X.API + "/broadcasts", "POST")
        deo = lambda h: sorted(h["Authorization"][6:].split(", ")) if isinstance(h, dict) else sorted(h[6:].split(", "))
        self.assertEqual(deo(X.potpis("POST", X.API + "/broadcasts", k, "abc", 123)), deo(z))


if __name__ == "__main__":
    unittest.main()
