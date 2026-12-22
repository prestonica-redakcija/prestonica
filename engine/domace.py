"""Slike za domaće vesti (Daniel, 22.12.2026, odluka P9): naša banka i zvanični izvori, bez stranog stoka.

Povod: vest o kandidatima za mandatara dobila je sa Unsplash-a nepoznate mlade sa flašama, a vest o eksploziji
u Bariču kuću iz Nju Orleansa posle uragana Katrina. Pravila i spiskovi su u config/slike.yaml.
"""
from __future__ import annotations

from urllib.parse import unquote

from .util import fold


class PravilaSlika:
    def __init__(self, podesavanja: dict | None):
        p = podesavanja or {}
        self.ukljuceno = bool(p.get("samo_nase_na_domacim", False))
        self.zabranjene = [z for z in (str(x).strip().lower() for x in p.get("zabranjene") or []) if z]
        self.strane_u_banci = {str(x) for x in p.get("strane_u_banci") or []}
        self.rezerva = p.get("rezerva_domace") or {}
        self.uvek = set(p.get("uvek_domace") or [])
        self.bez_mesta = set(p.get("domace_bez_mesta") or [])
        self.pojmovi = [fold(str(x)) for x in p.get("domaci_pojmovi") or []]
        self.mesta = {fold(str(x)) for x in p.get("domaca_mesta") or []}

    def zabranjena(self, img: dict | None) -> bool:
        """Slika sa spiska zabranjenih, po delu adrese, linka ili naziva fajla."""
        if not img or not self.zabranjene:
            return False
        ref = f"{img.get('src') or ''} {img.get('link') or ''}"
        ref = (ref + " " + unquote(ref)).lower()
        return any(z in ref for z in self.zabranjene)

    def _domaci_pojam(self, a: dict) -> bool:
        for t in [a.get("headline", "")] + list(a.get("tags") or []):
            f = fold(str(t))
            if any(w.startswith(("srbij", "srpsk")) for w in f.split()):
                return True
            if any(f" {p} " in f" {f} " for p in self.pojmovi):
                return True
        return False

    def domaca(self, a: dict) -> bool:
        rubrika = a.get("section", "")
        if rubrika in self.uvek:
            return True
        mesta = [fold(str(m)) for m in a.get("places") or [] if str(m).strip()]
        if any(m in self.mesta for m in mesta):
            return True
        if rubrika == "svet":
            return False
        return self._domaci_pojam(a) or (rubrika in self.bez_mesta and not mesta)

    def samo_nase(self, a: dict) -> bool:
        """Ova vest ne sme da dobije stranu stok sliku."""
        return self.ukljuceno and self.domaca(a)
