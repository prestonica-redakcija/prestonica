"""Unsplash slike idu u veličini koja treba mestu, ostali izvori ostaju kakvi su bili."""
import unittest

from engine.build import _img_srcset, _img_url

U = "https://images.unsplash.com/photo-1?ixid=abc&ixlib=rb-4.1.0&w=1600&q=80&fm=jpg&fit=max"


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

    def test_ostali_izvori(self):
        self.assertEqual(_img_url(art("foto/x.jpg", local=True), "../", "l"), "../foto/x.jpg")
        self.assertEqual(_img_url(art("https://primer.rs/a.jpg?w=1600"), "", "s"), "https://primer.rs/a.jpg?w=1600")


if __name__ == "__main__":
    unittest.main()
