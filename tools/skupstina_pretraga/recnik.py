"""Srpski rečnik (LibreOffice sr-Latn, latinica): da li reč postoji. Preuzima se jednom u ~/.cache/prestonica-recnik."""
import pickle
import re
import urllib.request
from pathlib import Path

KES = Path.home() / ".cache" / "prestonica-recnik"
IZVOR = "https://raw.githubusercontent.com/LibreOffice/dictionaries/master/sr/sr-Latn."
_recnik = None
_znam: dict[str, bool] = {}


def _ucitaj():
    from spylls.hunspell import Dictionary
    KES.mkdir(parents=True, exist_ok=True)
    for e in ("aff", "dic"):
        f = KES / f"sr-Latn.{e}"
        if not f.exists():
            t = urllib.request.urlopen(IZVOR + e, timeout=60).read()
            f.write_bytes(t)
    return Dictionary.from_files(str(KES / "sr-Latn"))


if (KES / "kes.pkl").exists():
    _znam = pickle.loads((KES / "kes.pkl").read_bytes())


def ok(rec: str) -> bool:
    global _recnik
    w = re.sub(r"^\W+|\W+$", "", rec)
    if not w or not w.isalpha():
        return True
    if w not in _znam:
        _recnik = _recnik or _ucitaj()
        _znam[w] = bool(_recnik.lookup(w) or _recnik.lookup(w.lower()))
    return _znam[w]


def snimi():
    KES.mkdir(parents=True, exist_ok=True)
    (KES / "kes.pkl").write_bytes(pickle.dumps(_znam))
