"""X čitanje: kad je kredit portalovog ključa potrošen (402), prelazi se na ključ za objave, najviše jednom.

  python -m unittest tests.test_x_rezerva
"""
import unittest
from unittest import mock

from engine import xposts as X


class Odg:
    def __init__(self, kod):
        self.status_code = kod


class Rezerva(unittest.TestCase):
    def krug(self, kodovi, token="NOVI"):
        zvano = []

        def get(url, headers, **kw):
            zvano.append(headers["Authorization"])
            return Odg(kodovi[len(zvano) - 1])
        h = {"Authorization": "Bearer STARI"}
        with mock.patch.object(X.requests, "get", get), mock.patch.object(X, "rezervni_token", return_value=token) as rt:
            r = [X._get("u", headers=h).status_code for _ in range(2)]
        return r, zvano, rt.call_count

    def test_prelazi_i_ostaje(self):
        r, zvano, n = self.krug([402, 200, 200])
        self.assertEqual((r, zvano, n), ([200, 200], ["Bearer STARI", "Bearer NOVI", "Bearer NOVI"], 1))

    def test_i_rezerva_prazna_bez_vrtenja(self):
        r, zvano, n = self.krug([402, 402, 402])
        self.assertEqual((r, len(zvano), n), ([402, 402], 3, 1))

    def test_bez_rezervnog_kljuca(self):
        self.assertEqual(self.krug([402, 402], token="")[0], [402, 402])

    def test_dok_ima_kredita_nema_promene(self):
        r, zvano, n = self.krug([200, 200])
        self.assertEqual((zvano, n), (["Bearer STARI"] * 2, 0))


if __name__ == "__main__":
    unittest.main()
