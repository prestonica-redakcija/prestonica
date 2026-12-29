"""Čuvar slike: restart pregledača kad stranica programa potroši previše memorije, ali ne usred prenosa.

  python -m unittest tests.test_cuvar_slike
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tv"))
try:
    import playwright.sync_api  # noqa: F401
except ImportError:             # za ove provere pregledač nije potreban
    sys.modules["playwright"] = types.ModuleType("playwright")
    lazni = types.ModuleType("playwright.sync_api")
    lazni.sync_playwright = None
    sys.modules["playwright.sync_api"] = lazni

import cuvar_slike as CS  # noqa: E402


class Memorija(unittest.TestCase):
    def test_restart_samo_u_petlji(self):
        self.assertTrue(CS.previse_memorije(2500, "petlja"))
        for s in ("uzivo", "vesti", "rezime", "dnevnik", "najava", "posle", ""):
            self.assertFalse(CS.previse_memorije(2500, s), s)

    def test_ispod_granice_nikad_iznad_tvrde_uvek(self):
        self.assertFalse(CS.previse_memorije(1200, "petlja"))
        self.assertTrue(CS.previse_memorije(4100, "uzivo"))

    def test_cita_najveci_renderer(self):
        with tempfile.TemporaryDirectory() as t:
            for pid, vrsta, kb in (("10", "renderer", 409600), ("11", "renderer", 2526740), ("12", "gpu-process", 9999999)):
                d = Path(t) / pid
                d.mkdir()
                (d / "cmdline").write_bytes(b"chromium\0--type=" + vrsta.encode() + b"\0")
                (d / "status").write_text(f"Name:\tchromium\nVmRSS:\t {kb} kB\n")
            (Path(t) / "13").mkdir()     # proces koji se upravo gasi
            self.assertEqual(CS.memorija_mb(Path(t)), 2526740 // 1024)


if __name__ == "__main__":
    unittest.main()
