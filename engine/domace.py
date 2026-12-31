"""Slike za domaće vesti (Daniel, 22.12.2026, odluka P9): naša banka i zvanični izvori, bez stranog stoka.

Povod: vest o kandidatima za mandatara dobila je sa Unsplash-a nepoznate mlade sa flašama, a vest o eksploziji
u Bariču kuću iz Nju Orleansa posle uragana Katrina. Pravila i spiskovi su u config/slike.yaml.
"""
from __future__ import annotations

import re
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
        self.rezerva_sport = p.get("rezerva_sport") or {}
        self.klub_slike = {f: [fold(str(k)) for k in v] for f, v in (p.get("klub_slike") or {}).items()}
        self.mesta = {fold(str(x)) for x in p.get("domaca_mesta") or []}

    def zabranjena(self, img: dict | None) -> bool:
        """Slika sa spiska zabranjenih, po delu adrese, linka ili naziva fajla."""
        if not img or not self.zabranjene:
            return False
        ref = f"{img.get('src') or ''} {img.get('link') or ''}"
        ref = (ref + " " + unquote(ref)).lower()
        return any(z in ref for z in self.zabranjene)

    def sport_rezerva(self, a: dict, domaca: bool) -> list[str]:
        """Slike rubrike za sport o kom vest govori. Prazno kad se sport ne prepozna ili za njega nema slike."""
        t = " " + " ".join(re.findall(r"\w+", fold(" ".join([a.get("headline", ""), *map(str, a.get("tags") or []), a.get("lead", "")])))) + " "
        def pogodaka(reci: list) -> int:
            return sum(t.count(f" {k} " if len(k) <= 3 else f" {k}") for k in (fold(str(r)) for r in reci))
        ime, n = max(((k, pogodaka(v.get("reci") or [])) for k, v in self.rezerva_sport.items()), key=lambda x: x[1], default=("", 0))
        if not n:
            return []
        slike = list(self.rezerva_sport[ime].get("domace" if domaca else "strane") or [])
        svoje = [f for f in slike if any(f" {k}" in t for k in self.klub_slike.get(f, []))]
        return svoje or slike

    def _domaci_pojam(self, a: dict) -> bool:
        # oznaka "srpski fudbaleri" ne čini domaćom vest o klubu iz inostranstva; naslov čini
        strani_sport = a.get("section") == "sport" and bool(a.get("places"))
        for n, t in enumerate([a.get("headline", "")] + list(a.get("tags") or [])):
            f = fold(str(t))
            if not (n and strani_sport) and any(w.startswith(("srbij", "srpsk")) for w in f.split()):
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
