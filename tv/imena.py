"""Provera imena u prepisu i tekstovima Videoteke prema spisku ličnosti.

Povod (28.12.2026): prepis je „Saičić“ pisao kao „Sajčić“ i „Barič“ kao „Barić“, pa je greška otišla u naslov, opis,
poglavlja, oznake i titl dva snimka.

Spisak: `imena` u config/videoteka.yaml (osobe i mesta, dopunjava se ručno), config/licnosti.yaml i osobe iz
config/oznake.yaml (stavke koje imaju stranku). Ispravlja se SAMO reč koja zvuči isto kao ime sa spiska (j/i, č/ć,
kvačice, dupla slova) ili je upisana kao poznata greška (`greske`); padež ostaje. Pravila protiv pogrešne ispravke:
  * prezime se menja samo uz ime te osobe, ili samo kad je ta osoba u istom tekstu već navedena punim imenom;
  * prezime uz tuđe lično ime (Petar Sajčić) ostaje kako jeste;
  * ako dve osobe sa spiska imaju prezimena koja isto zvuče a pišu se različito, prezime bez imena se ne dira.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

import yaml

log = logging.getLogger("videoteka")
LICNOSTI = Path(os.environ.get("LICNOSTI", "/config/licnosti.yaml"))
OZNAKE = Path(os.environ.get("OZNAKE", "/config/oznake.yaml"))

_BEZ = str.maketrans({"đ": "dj", "ž": "z", "č": "c", "ć": "c", "š": "s"})
NASTAVCI = {"", "a", "u", "e", "i", "o", "om", "em", "ov", "ev", "ova", "eva", "ove", "eve", "ovo", "evo", "ovi", "evi",
            "ovog", "evog", "ovom", "evom", "ovu", "evu", "ima"}
_REC = re.compile(r"^([^\w]*)([^\W\d_]+)(.*)$", re.S)       # znaci ispred, reč, ostatak (interpunkcija)
_KRAJ = re.compile(r"[.!?:;,|\n)]")


def _zvuk(t: str) -> str:
    """Kako reč zvuči: bez kvačica, j = i, bez dupliranja."""
    return re.sub(r"(.)\1+", r"\1", t.lower().translate(_BEZ).replace("j", "i"))


def _koren(ime: str) -> str:
    return ime[:-1] if len(ime) > 3 and ime[-1] in "aeo" else ime


def _padez(rec: str, oblik: str) -> str | None:
    """Nastavak reči ako je ona padež datog oblika (po zvuku), inače None."""
    k, z = _zvuk(_koren(oblik)), _zvuk(rec)
    if not z.startswith(k) or z[len(k):] not in NASTAVCI:
        return None
    n = len(z) - len(k)
    return rec[len(rec) - n:].lower() if n else ""


class Imena:
    def __init__(self, stavke: list):
        self.osobe: list[tuple[list[str], str, list[str]]] = []      # (ostala imena, prezime, poznate greške prezimena)
        self.mesta: list[tuple[str, list[str]]] = []
        vidjeno = set()
        for s in stavke:
            s = s if isinstance(s, dict) else {"ime": s}
            delovi = str(s.get("ime") or "").split()
            if not delovi or " ".join(delovi) in vidjeno:
                continue
            vidjeno.add(" ".join(delovi))
            greske = [str(g) for g in s.get("greske") or []]
            if len(delovi) == 1:
                self.mesta.append((delovi[0], greske))
            else:
                self.osobe.append((delovi[:-1], delovi[-1], greske))

    def spisak(self) -> list[str]:
        return [" ".join([*i, p]) for i, p, _ in self.osobe] + [m for m, _ in self.mesta]

    @staticmethod
    def _zameni(rec: str, tacno: str, greske: list[str]) -> str | None:
        """Ispravno napisana reč (isti padež) ako reč zvuči kao ime sa spiska, inače None."""
        for oblik in [tacno, *greske]:
            n = _padez(rec, oblik)
            if n is None:
                continue
            nova = _koren(tacno) + n
            return nova.upper() if rec.isupper() and len(rec) > 1 else nova.lower() if rec.islower() else nova
        return None

    def reci(self, tokeni: list[str], oznaka: bool = False, prisutne: set[int] | None = None) -> list[str]:
        """Ispravlja spisak reči; broj reči ostaje isti (vreme reči u titlu ostaje tačno).
        oznaka = oznake za pretragu, gde su i imena malim slovima; prisutne = osobe već navedene punim imenom
        (u drugom delu istog teksta), dopunjava se u hodu."""
        m = [_REC.match(t) for t in tokeni]
        rec = [x.group(2) if x else "" for x in m]
        ime_moze = [bool(r) and (oznaka or r[0].isupper()) for r in rec]
        prisutne = set() if prisutne is None else prisutne
        novo: dict[int, str] = {}

        def ispred(i: int) -> str:
            """Prethodna reč iste rečenice ako može biti lično ime (prazno na početku ili posle znaka)."""
            if i == 0 or not ime_moze[i - 1] or m[i].group(1) or _KRAJ.search(m[i - 1].group(3)):
                return ""
            return rec[i - 1]

        for i, r in enumerate(rec):
            p = ispred(i) if ime_moze[i] else ""
            if not p:
                continue
            for n, (imena, prezime, greske) in enumerate(self.osobe):
                if any(_padez(p, x) is not None for x in imena) and (z := self._zameni(r, prezime, greske)):
                    novo[i] = z
                    prisutne.add(n)
                    break
        for i, r in enumerate(rec):
            if i in novo or not ime_moze[i]:
                continue
            p = ispred(i)
            if p and not (oznaka and len(p) <= 2):      # reč ispred može biti tuđe lično ime: ne pogađaj
                continue
            mesta = {x for t, g in self.mesta if (x := self._samo(r, t, g))}
            sve = mesta | {x for _, t, g in self.osobe if (x := self._samo(r, t, g))}
            moze = mesta | {x for n in prisutne if (x := self._samo(r, self.osobe[n][1], self.osobe[n][2]))}
            if len(sve) == 1 and moze == sve:
                novo[i] = sve.pop()
        return [f"{m[i].group(1)}{novo[i]}{m[i].group(3)}" if i in novo else t for i, t in enumerate(tokeni)]

    def _samo(self, rec: str, tacno: str, greske: list[str]) -> str | None:
        """Ime bez ličnog imena ispred: „c“ umesto „ć/č“ nije dovoljno (Orlica nije Orlić)."""
        if "c" in rec.lower() and "c" not in tacno.lower():
            return None
        return self._zameni(rec, tacno, greske)

    def tekst(self, t: str, oznaka: bool = False, prisutne: set[int] | None = None) -> str:
        d = re.split(r"(\s+)", t or "")
        d[::2] = self.reci(d[::2], oznaka, prisutne)
        return "".join(d)

    def meta(self, j: dict) -> dict:
        """Tekstovi koje je napisao Claude (naslov, opis, poglavlja, tačke, govornici, oznake)."""
        def prolaz(prisutne: set[int]) -> dict:
            def f(v, oznaka=False):
                return self.tekst(v, oznaka, prisutne) if isinstance(v, str) else v
            n = dict(j)
            for k in ("tema", "dogadjaj", "red1", "red2", "opis"):
                if k in n:
                    n[k] = f(n[k])
            for k, polja in (("poglavlja", ("naslov",)), ("tacke", ("naslov",)), ("govornici", ("ime", "uloga"))):
                if isinstance(n.get(k), list):
                    n[k] = [{a: f(b) if a in polja else b for a, b in x.items()} if isinstance(x, dict) else x for x in n[k]]
            if isinstance(n.get("oznake"), list):
                n["oznake"] = [f(o, True) for o in n["oznake"]]
            return n
        prisutne: set[int] = set()
        prolaz(prisutne)                 # prvo ko je naveden punim imenom, pa ispravka u svim poljima
        return prolaz(prisutne)


def ucitaj(konfig: dict, licnosti: Path = LICNOSTI, oznake: Path = OZNAKE) -> Imena:
    stavke = list(konfig.get("imena") or [])
    for f, kljuc, uslov in ((licnosti, "licnosti", None), (oznake, "oznake", "stranka")):
        try:
            stavke += [{"ime": o["ime"]} for o in (yaml.safe_load(f.read_text()) or {}).get(kljuc) or []
                       if o.get("ime") and (not uslov or o.get(uslov))]
        except Exception as e:
            log.info("Videoteka: spisak imena %s nije učitan: %s", f.name, e)
    return Imena(stavke)
