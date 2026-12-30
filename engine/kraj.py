"""Alat „Kako je glasao tvoj kraj“ (kraj.html): rezultat predsedničkih izbora 27.12.2026. po biračkom mestu, sa pretragom po ulici.

Podaci su u data/kraj/: zbir.json (opštine, mapa, raspodela izlaznosti), mesta.json (mesto -> opština) i o/<opština>.json
(biračka mesta i ulice). Prave se van portala, iz tabele RIK-a i odluka izbornih komisija; ovde se samo proveravaju i kopiraju.
Biračko mesto: [broj, naziv, mesto, adresa, upisano, glasalo, nevažeći, Saičić, Dačić, Karić, oktobar: upisano, glasalo, dve liste,
zastavica (0 u redu, 1 nije obrađeno, 2 skriveno zbog tajnosti, 3 pogrešan upis kod RIK-a), napomena, zapisnik].
Tajnost glasa: za koga se glasalo stoji samo gde je glasalo bar 10 ljudi i gde svi glasovi nisu za istog kandidata.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
from pathlib import Path

from .util import age_hours, latin, stems

log = logging.getLogger("prestonica")

STRANA = "kraj.html"
DIR = "kraj"
TRAKA_DO = "2027-01-10"   # poslednji dan trake ka alatu na naslovnoj, u pretrazi i na strani 404; posle toga se sama sklanja
VIDEO = {"id": "x-UzLOUh4MY", "naslov": "Ko je ostao kod kuće? Izbori 2026. u brojkama"}   # naš video o istim podacima
TEKST = "vesti/izlaznost-100-odsto-pozega-zapisnik.html"   # naš tekst o pogrešnim upisima u tabeli RIK-a

# Tri vesti ispod rezultata (P19, 30.12.2026): alat dovodi mnogo ljudi, a skoro niko od njih nije otvarao vest
IZBORI = re.compile(r"(?i)\bpredsedničk\w+ izbor\w*|\bizlaznost\w*|\bizbori po\b|\bRIK\b|\bbirač\w*|\bglasač\w*")
IZLAZNOST = re.compile(r"(?i)\bizlaznost\w*|\bglasal\w*|\bbirač\w*|\bpo opštinama\b|\bRIK\b")   # zbog ovoga je čitalac došao u alat
OPSTE = {"izbor", "izlaz", "preds", "glas", "odst"}   # koreni koje ima skoro svaki naslov o izborima, pa ne govore da je priča ista
VESTI_SATI = 96        # starija vest o rezultatu ima stare brojeve
VESTI_POLUZIVOT = 36   # sati; na naslovnoj je 6, a uz rezultat se čita i jučerašnja


def ucitaj(root: Path) -> dict:
    """Zbirni podaci; greška ako se mesta ne slažu sa zbirom ili ako bi neki podatak otkrio tuđi glas, da takva strana nikad ne izađe."""
    d = Path(root) / "data" / DIR
    z = json.loads((d / "zbir.json").read_text(encoding="utf-8"))
    mesta = obradjeno = 0
    for j in z["j"]:
        o = json.loads((d / "o" / f"{j['id']}.json").read_text(encoding="utf-8"))
        if len(o["b"]) != j["m"]:
            raise ValueError(f"{j['id']}: {len(o['b'])} biračkih mesta, u zbiru {j['m']}")
        for b in o["b"]:
            mesta += 1
            if b[5] is None:
                continue
            obradjeno += 1
            glasovi = b[7:10]
            if b[14] == 2:
                if any(x is not None for x in b[6:10]):
                    raise ValueError(f"{j['id']} {b[0]}: skriveno mesto ima glasove")
            elif None in glasovi or b[5] < 10 or max(glasovi) == sum(glasovi):
                raise ValueError(f"{j['id']} {b[0]}: glasovi moraju da budu skriveni")
    if (mesta, obradjeno) != (z["m"], z["mo"]):
        raise ValueError(f"biračkih mesta {mesta}, obrađeno {obradjeno}; u zbiru {z['m']} i {z['mo']}")
    return z


def ispravno(root: Path) -> bool:
    """Da li podaci postoje i slažu se. Strana i veza ka njoj u podnožju idu samo tada."""
    if not (Path(root) / "data" / DIR / "zbir.json").exists():
        return False
    try:
        ucitaj(root)
    except (ValueError, KeyError, TypeError, IndexError, OSError) as e:
        log.warning("podaci za kraj.html nisu ispravni: %s", e)
        return False
    return True


def traka(dan: str) -> bool:
    """Da li tog dana (GGGG-MM-DD) stoji traka ka alatu."""
    return dan <= TRAKA_DO


def _razlicite(arts: list[dict], koliko: int) -> list[dict]:
    """Prvih nekoliko vesti, bez dve o istoj stvari i bez dve sa istom slikom. Ovde slika nosi vest, pa ide samo naša ili ona koju je
    motor izmerio (zakon 4): slika koju nije uspeo da preuzme čitaocu ostaje prazna ili mutna."""
    out: list[tuple[set, str, dict]] = []
    for a in arts:
        img = a.get("image") or {}
        s, slika = stems(a["headline"]) - OPSTE, img.get("src", "")
        if not slika or not (img.get("local") or (img.get("kvalitet") or {}).get("ok")):
            continue
        if any(slika == sl or len(s & st) >= 0.5 * max(1, min(len(s), len(st))) for st, sl, _ in out):
            continue
        out.append((s, slika, a))
        if len(out) == koliko:
            break
    return [a for _, _, a in out]


def vesti(arts: list[dict], koliko: int = 3) -> tuple[str, list[dict]]:
    """Naslov i vesti ispod rezultata: najvažnije skorašnje o izborima, one o izlaznosti pre čestitki i izjava. Kad ih je premalo, glavne
    iz politike (arts je poređan kao za naslovnu), pa ovde nikad ne stoje bajate vesti. Ako ni njih nema dovoljno, blok se ne prikazuje."""
    def sati(a: dict) -> float:
        return age_hours(a.get("prepisano") or a["published"])

    def tezina(a: dict) -> float:
        return float(a.get("importance") or 5) * 0.5 ** (sati(a) / VESTI_POLUZIVOT) * (1.5 if IZLAZNOST.search(latin(a["headline"])) else 1)

    pol = [a for a in arts if a.get("section") == "politika" and a.get("kind") == "vest"]
    izb = [a for a in pol if sati(a) <= VESTI_SATI and IZBORI.search(latin(a["headline"]))]
    izb.sort(key=tezina, reverse=True)
    for naslov, lista in (("Vesti o izborima", izb), ("Vesti iz politike", pol)):
        t = _razlicite(lista, koliko)
        if len(t) == koliko:
            return naslov, t
    return "", []


def napravi(render, out: Path, root: Path, arts: list[dict] = ()) -> bool:
    root, out = Path(root), Path(out)
    if not ispravno(root):
        return False
    z = ucitaj(root)
    put = {}
    for ext in ("css", "js"):
        t = (root / "static" / f"kraj.{ext}").read_bytes()
        put[ext] = f"static/kraj.{hashlib.md5(t).hexdigest()[:10]}.{ext}"
        (out / "static").mkdir(parents=True, exist_ok=True)
        (out / put[ext]).write_bytes(t)
    # svi podaci u jednom folderu sa otiskom, da pregledač posle novog preseka ne pomeša stare i nove brojeve
    izvor = root / "data" / DIR
    fajlovi = [izvor / "zbir.json", izvor / "mesta.json", *(izvor / "o" / f"{j['id']}.json" for j in z["j"])]
    h = hashlib.md5()
    for f in fajlovi:
        h.update(f.read_bytes())
    baza = f"{DIR}/{h.hexdigest()[:10]}/"
    (out / baza / "o").mkdir(parents=True, exist_ok=True)
    for f in fajlovi:
        shutil.copyfile(f, out / baza / f.relative_to(izvor))
    (out / "og").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "static" / "brand" / "kraj-og.jpg", out / "og" / "kraj.jpg")
    try:
        naslov, tri = vesti(list(arts))
    except Exception as e:   # vesti su dodatak: greška u njima ne sme da skloni alat sa portala
        log.warning("vesti ispod rezultata nisu izabrane: %s", e)
        naslov, tri = "", []
    render(STRANA, STRANA, active="kraj", title="Kako je glasao tvoj kraj", kraj_css=put["css"], kraj_js=put["js"], kraj_baza=baza, kraj_video=VIDEO,
           kraj_vesti=tri, kraj_vesti_naslov=naslov, kraj_tekst=TEKST if any(a.get("_url") == TEKST for a in arts) else "")
    return True
