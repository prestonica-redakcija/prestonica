"""Unsplash i Wikimedia slike idu u veličini koja treba mestu, ostali izvori ostaju kakvi su bili."""
import re
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from engine import kvalitet
from engine.build import _img_srcset, _img_url

U = "https://images.unsplash.com/photo-1?ixid=abc&ixlib=rb-4.1.0&w=1600&q=80&fm=jpg&fit=max"
V = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Slika.jpg?utm_source=commons.wikimedia.org&utm_content=thumbnail_unscaled"


def art(src, **k):
    return {"image": {"src": src, **k}}


class Velicina(unittest.TestCase):
    def test_unsplash(self):
        self.assertEqual(_img_url(art(U), "", "s"), "https://images.unsplash.com/photo-1?ixid=abc&ixlib=rb-4.1.0&w=330&q=70&auto=format&fit=max")
        self.assertIn("&w=1100&", _img_url(art(U), "", "m"))
        self.assertIn("&w=1400&", _img_url(art(U), "", "l"))

    def test_srcset(self):
        self.assertEqual([d.split()[1] for d in _img_srcset(art(U)).split(", ")], ["800w", "1100w", "1400w"])
        self.assertEqual(_img_srcset(art("foto/x.jpg", local=True)), "")
        self.assertEqual(_img_srcset(art("https://images.unsplash.com/photo-1")), "")
        self.assertEqual(_img_srcset({}), "")

    def test_vikimedija_samo_velicine_koje_prihvata(self):
        spisak = {20, 40, 60, 120, 250, 330, 500, 960, 1280, 1920, 3840}   # https://www.mediawiki.org/wiki/Common_thumbnail_sizes
        for v in ("s", "m", "l"):
            self.assertIn(int(re.search(r"/(\d+)px-Slika\.jpg$", _img_url(art(V), "", v)).group(1)), spisak)
        # original od 1000 px: manja verzija postoji, veća ne, pa ide on sam
        mala = art(V, kvalitet={"ok": True, "w": 1000, "h": 700})
        self.assertTrue(_img_url(mala, "", "m").endswith("/960px-Slika.jpg"))
        self.assertEqual(_img_url(mala, "", "l"), V.split("?")[0])

    def test_sitan_original_ne_prolazi(self):
        with mock.patch.object(kvalitet, "_preuzmi", lambda u: Image.new("RGB", (144, 192)) if u == V.split("?")[0] else None):
            q = kvalitet.proceni({"src": V}, Path("."))
        self.assertEqual((q["ok"], q["razlog"]), (False, "mala rezolucija 144x192"))
        with mock.patch.object(kvalitet, "_preuzmi", lambda u: None):   # mreža ne radi: ne sudi se
            self.assertIsNone(kvalitet.proceni({"src": V}, Path(".")))

    def test_ostali_izvori(self):
        self.assertEqual(_img_url(art("foto/x.jpg", local=True), "../", "l"), "../foto/x.jpg")
        self.assertEqual(_img_url(art("https://primer.rs/a.jpg?w=1600"), "", "s"), "https://primer.rs/a.jpg?w=1600")


if __name__ == "__main__":
    unittest.main()
