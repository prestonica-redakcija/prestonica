"""Naš snimak otpremljen ponovo (ispravljen zvuk ili slika): portal svuda prikazuje novi, stara adresa vodi na novi (29.12.2026).

  python -m unittest tests.test_zamenjen_snimak
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import kraj, objave_x  # noqa: E402
from engine.util import now_utc  # noqa: E402

ZAM = (yaml.safe_load((ROOT / "config/portal.yaml").read_text(encoding="utf-8"))["nas_kanal"].get("zamenjeni")) or {}


class Spisak(unittest.TestCase):
    def test_ispravni_id_i_bez_lanca(self):
        for stari, novi in ZAM.items():
            self.assertRegex(str(stari), r"^[\w-]{11}$")
            self.assertRegex(str(novi), r"^[\w-]{11}$")
            self.assertNotIn(novi, ZAM, "novi snimak je i sam zamenjen: upiši krajnji ID")

    def test_alat_ne_vodi_na_povuceni_snimak(self):
        self.assertNotIn(kraj.VIDEO["id"], ZAM)


class ObjavaNaX(unittest.TestCase):
    """Ispravljena verzija nije nova objava: automat za X je ne objavljuje drugi put."""

    def _objavljeno(self, vid):
        cfg = SimpleNamespace(portal={"x_objave": {"ukljuceno": True, "video_dnevno": 5}, "nas_kanal": {"zamenjeni": {"stari000001": "novi0000001"}}})
        state = {"x_objave": {"video_vidjen": {vid: 1.0e12}}}
        v = {"id": vid, "nas": True, "slug": "film", "naslov": "Film", "opis": "", "published": now_utc().isoformat()}
        with mock.patch.object(objave_x, "_auth", return_value="x"), mock.patch.object(objave_x.time, "time", return_value=1.0e12 + 3600), \
                mock.patch.object(objave_x.requests, "post") as post:
            post.return_value = SimpleNamespace(status_code=500, json=lambda: {})
            objave_x.post_video(cfg, state, [v])
        return post.called

    def test_nov_snimak_ide(self):
        self.assertTrue(self._objavljeno("drugi000001"))

    def test_ispravljena_verzija_ne_ide(self):
        self.assertFalse(self._objavljeno("novi0000001"))


if __name__ == "__main__":
    unittest.main()
