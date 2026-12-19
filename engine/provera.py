"""Provera pre objave (kod, bez modela, besplatno).

Tri pravila iz skupa poznatih grešaka Prestonice (Riznica, 6.12.2026):
  1. slika: fotografija nosi ime osobe koja nije u naslovu ni leadu (ili je reč iz teksta shvaćena kao predmet,
     npr. "Nova" kao automobil Chevrolet Nova)
  2. ime: ista osoba u dve verzije (Sajčić / Saičić), u tekstu ili prema imenima iz poslednjih 30 dana
  3. broj: broj iz naslova kog nema u leadu ni u tekstu

Režim se bira promenljivom PROVERA_PRE_OBJAVE:
  "oznaci"                  nalazi se upisuju u članak (polje "provera") i u log, objava ide dalje
  "zameni" (podrazumevano)  kao "oznaci", a sporna slika se menja neutralnom ilustracijom pre objave
                            (Daniel 19.12.2026: pogrešna slika nikad ne sme da izađe, ni na sat vremena)
  "iskljuceno"              ništa
"""
from __future__ import annotations

import os
import re
from urllib.parse import unquote

from .subjekat import glavna_osoba, slika_odgovara
from .util import fold

# Reči koje u nazivu fajla znače predmet, ne osobu ni temu (pravi primer: Chevrolet Nova uz "N1 i Nova").
PREDMETI = {"chevrolet", "ford", "opel", "toyota", "volkswagen", "car", "automobile", "sedan", "coupe"}


def rezim() -> str:
    r = os.environ.get("PROVERA_PRE_OBJAVE", "zameni").strip().lower()
    return r if r in {"oznaci", "zameni", "iskljuceno"} else "zameni"


def _naziv_slike(img: dict) -> str:
    src = (img or {}).get("src", "") + " " + (img or {}).get("link", "")
    if not any(h in src for h in ("wikimedia", "wikipedia", "twimg")):
        return ""
    f = unquote(unquote(src.split()[0].split("?")[0].split("/")[-1]))
    f = re.sub(r"^\d+px-", "", f)
    f = re.sub(r"\.(jpe?g|png|webp|gif)$", "", f, flags=re.I)
    return fold(f.replace("_", " "))


def _tekst(a: dict) -> str:
    b = a.get("body") or []
    return " ".join(b) if isinstance(b, list) else str(b)


def _slicna(x: str, y: str) -> bool:
    nx, ny = fold(x).split(), fold(y).split()
    if nx == ny or len(nx) < 2 or len(nx) != len(ny) or nx[:-1] != ny[:-1]:
        return False
    a, b = nx[-1], ny[-1]
    # najviše jedno slovo razlike (Sajčić/Saičić, Arakči/Aragči, Šoškić/Šošić); veća razlika je druga osoba
    return a[:2] == b[:2] and _razlika(a, b) <= 1


def _razlika(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 1:
        return 2
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def proveri(a: dict, poznata_imena: dict[str, int] | None = None) -> list[dict]:
    """Vrati listu nalaza [{"tip", "ozbiljnost", "opis"}]. poznata_imena: ime -> broj tekstova u 30 dana."""
    nalazi: list[dict] = []
    glava = fold(a.get("headline", "") + " " + a.get("lead", "")).split()
    img = a.get("image") or {}
    naziv = _naziv_slike(img)

    # 1. slika
    osoba = img.get("osoba") or ""
    if osoba and not img.get("ilustracija") and not slika_odgovara(osoba, a):
        # Daniel 19.12.2026: lice na slici mora biti glavna osoba naslova (engine/subjekat.py), 100%
        g = glavna_osoba(a)
        nalazi.append({"tip": "slika", "ozbiljnost": "visoka",
                       "opis": f"Na slici je {osoba}, a vest je o {g}" if g else
                               f"Na slici je {osoba}, a ta osoba nije glavna osoba naslova"})
    if naziv and not nalazi:
        reci = set(naziv.split())
        tema = set(glava) | set(fold(" ".join(str(t) for t in a.get("tags") or [])).split())
        if (reci & PREDMETI) - tema:
            nalazi.append({"tip": "slika", "ozbiljnost": "visoka",
                           "opis": f"Slika je predmet ({naziv[:60]}), a ne osoba ili tema teksta"})
        for p in poznata_imena or {}:
            fp = fold(p).split()
            if len(fp) >= 2 and len(fp[-1]) > 4 and fp[-1] in reci and fp[0] in reci and fp[-1] not in glava:
                nalazi.append({"tip": "slika", "ozbiljnost": "visoka",
                               "opis": f"Na slici je verovatno {p}, a ta osoba nije u naslovu ni leadu"})
                break

    # 2. ime u dve verzije
    ljudi = [str(x) for x in a.get("people") or []]
    for i, x in enumerate(ljudi):
        for y in ljudi[i + 1:]:
            if _slicna(x, y):
                nalazi.append({"tip": "ime", "ozbiljnost": "srednja", "opis": f"Dve verzije imena u tekstu: {x} / {y}"})
    for x in ljudi:
        for p, n in (poznata_imena or {}).items():
            if n >= 3 and (poznata_imena or {}).get(x, 0) < n and _slicna(x, p):
                nalazi.append({"tip": "ime", "ozbiljnost": "srednja",
                               "opis": f"{x} se razlikuje od češće verzije {p} ({n} tekstova)"})
                break

    # 3. broj iz naslova
    telo = a.get("lead", "") + " " + _tekst(a)
    telo_bez = telo.replace(".", "")
    for n in set(re.findall(r"\d[\d.,]*\d|\d", a.get("headline", ""))):
        if n not in telo and n.replace(".", "") not in telo_bez:
            nalazi.append({"tip": "broj", "ozbiljnost": "srednja", "opis": f"Broj {n} iz naslova nema u tekstu"})
    return nalazi


def imena_30_dana(articles: list[dict], age_hours) -> dict[str, int]:
    cnt: dict[str, int] = {}
    for x in articles:
        if age_hours(x.get("published", "")) <= 24 * 30:
            for p in x.get("people") or []:
                cnt[str(p)] = cnt.get(str(p), 0) + 1
    return cnt
