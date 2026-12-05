"""Videoteka Skupštine: svi snimci o Narodnoj skupštini od 1. novembra 2026.

Skupština briše svoje prenose sa YouTube kanala posle sednice, pa je ova
videoteka trajan zapis. Snimci se samo ugrađuju sa originalnih kanala
(nikad se ne postavljaju ponovo), a uz svaki stoji ime kanala.

Izvori: data/skupstina_videoteka.json (popunjeno unazad sa kanala medija)
i snimci iz state.json (videos + video_arhiva) koje prepozna o_skupstini.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .skupstina import _NE, _lat, o_skupstini

OD = "2026-11-01"
FAJL = "data/skupstina_videoteka.json"
NAS_KANAL = "Prestonica"
STRANI = {"POLITICO Europe"}   # strani kanal: "poslanici" i "parlament" su tamo tuđi

VRSTE = [("sednica", "Sednice"), ("izjava", "Izjave"), ("nas", "Naši snimci"), ("mediji", "Mediji")]
NAZIV = {"sednica": "Sednica", "izjava": "Izjava", "nas": "Naš snimak", "mediji": "Mediji"}

# Reči koje lako uhvate i ono što nije Skupština ("predsednica" sadrži "sednic"), zato granica reči.
_EXTRA = re.compile(r"skup[sš]tin|\bposlani|\bsednic|zasedanj|narodn\w+\s+skup", re.I)
# Skupština stranke, sednica REM-a ili saveta, parlamentarni izbori: nije Narodna skupština
_NE2 = re.compile(r"skup[sš]tin\w*\s+(sns|stranke|pokreta|udru[zž]enja|kluba|saveza)|sednic\w*\s+(rem|saveta|vlade|gradskog|odbora za)|"
                  r"parlamentarn\w+\s+izbor|izbor\w*\s+za\s+parlament", re.I)
_SEDNICA = re.compile(r"\bsednic|zasedanj|\bprenos|konstitutivn|plenarn|uživo|\blive\b|rasprav\w+ u skup|nastavak", re.I)
_IZJAVA = re.compile(r"konferencij|izjav|obraćanj|intervju|\bgost\b|govor\b|replik", re.I)
# "Ime Prezime: ..." ili "Ime i Ime: ..." na početku naslova je izjava
_GOVORNIK = re.compile(r"^[A-ZČĆŠĐŽ][a-zčćšđž.]+(?:,?\s+(?:i\s+)?[A-ZČĆŠĐŽ][a-zčćšđž.]+){0,3}\s*:\s")
_DANI = ["Ponedeljak", "Utorak", "Sreda", "Četvrtak", "Petak", "Subota", "Nedelja"]
_MESECI = ["januar", "februar", "mart", "april", "maj", "jun", "jul", "avgust", "septembar", "oktobar", "novembar", "decembar"]


def je_skupstina(tekst: str) -> bool:
    t = _lat(tekst or "")
    return (o_skupstini(t) or bool(_EXTRA.search(t))) and not _NE.search(t) and not _NE2.search(t)


def vrsta(v: dict) -> str:
    if v.get("nas") or v.get("kanal") == NAS_KANAL:
        return "nas"
    t = v.get("naslov") or v.get("title") or ""
    d = v.get("trajanje") or 0
    if _GOVORNIK.match(t):
        return "izjava"
    if _SEDNICA.search(t) and d >= 600:
        return "sednica"
    if _IZJAVA.search(t):
        return "izjava"
    if d >= 5400 or _SEDNICA.search(t):
        return "sednica"
    return "mediji"


def trajanje(s) -> str:
    try:
        s = int(s)
    except (TypeError, ValueError):
        return ""
    if s <= 0:
        return ""
    h, m, sek = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{sek:02d}" if h else f"{m}:{sek:02d}"


def dan_naslov(dt: datetime) -> str:
    return f"{_DANI[dt.weekday()]}, {dt.day}. {_MESECI[dt.month - 1]}"


def ucitaj(root: Path) -> list[dict]:
    p = Path(root) / FAJL
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8")) or []
    except Exception:
        return []


def sastavi(root: Path, state: dict, tz, blokira=lambda v: False) -> list[dict]:
    """Spaja sačuvanu videoteku i snimke iz stanja; bez duplikata, od 1. novembra, najnoviji prvi."""
    po_id: dict[str, dict] = {}
    for v in ucitaj(root):
        if v.get("id"):
            po_id[v["id"]] = dict(v)
    izvor = list((state.get("video_arhiva") or {}).values()) + list(state.get("videos") or [])
    for v in izvor:
        vid = v.get("id")
        if not vid or v.get("skip") or v.get("live") == "upcoming" or blokira(v):
            continue
        t = " ".join([v.get("naslov") or "", v.get("title") or "", " ".join(v.get("oznake") or [])])
        if vid not in po_id and (v.get("kanal") in STRANI or not je_skupstina(t)):
            continue
        r = po_id.setdefault(vid, {"id": vid})
        r["naslov"] = v.get("naslov") or v.get("title") or r.get("naslov", "")
        r["kanal"] = v.get("kanal") or r.get("kanal", "")
        if v.get("published"):          # tačno vreme iz našeg stanja ima prednost nad procenom
            r["published"] = v["published"]
            r.pop("procena", None)
        if v.get("nas"):
            r["nas"] = True
        if v.get("slug"):
            r["slug"] = v["slug"]
        if v.get("opis"):
            r["opis"] = v["opis"]
    out = []
    for v in po_id.values():
        if not v.get("published") or str(v["published"])[:10] < OD or not v.get("naslov"):
            continue
        try:
            dt = datetime.fromisoformat(str(v["published"]).replace("Z", "+00:00")).astimezone(tz)
        except Exception:
            continue
        v["vrsta"] = v.get("vrsta") if v.get("vrsta") in NAZIV and not (v.get("nas") or v.get("kanal") == NAS_KANAL) else vrsta(v)
        v["_dt"] = dt
        v["_dan"] = dt.date().isoformat()
        v["_dan_n"] = dan_naslov(dt)
        v["_sat"] = "" if v.get("procena") else dt.strftime("%H:%M")
        v["_traj"] = trajanje(v.get("trajanje"))
        v["_vrsta_n"] = NAZIV[v["vrsta"]]
        v["thumb"] = f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg"
        out.append(v)
    out.sort(key=lambda v: v["_dt"], reverse=True)
    return out


_MESECI_G = ["januara", "februara", "marta", "aprila", "maja", "juna", "jula", "avgusta", "septembra", "oktobra", "novembra", "decembra"]


def strana(items: list[dict]) -> dict:
    """Sve što šablon videoteke treba: dani, kanali, brojevi po vrsti i raspon datuma."""
    from collections import Counter
    dani: list[dict] = []
    for v in items:
        if not dani or dani[-1]["d"] != v["_dan"]:
            dani.append({"d": v["_dan"], "n": v["_dan_n"], "items": []})
        dani[-1]["items"].append(v)
    kanali = Counter(v.get("kanal") or "" for v in items)
    vrste = Counter(v["vrsta"] for v in items)
    raspon = ""
    if items:
        a, b = items[-1]["_dt"], items[0]["_dt"]
        raspon = (f"od {a.day}. {_MESECI_G[a.month - 1]}" + ("" if a.year == b.year else f" {a.year}.")
                  + f" do {b.day}. {_MESECI_G[b.month - 1]} {b.year}.")
    return {"dani": dani, "kanali": sorted((k for k in kanali if k), key=lambda k: (-kanali[k], k)), "kanali_n": dict(kanali),
            "vrste": [(k, n, vrste.get(k, 0)) for k, n in VRSTE], "raspon": raspon, "ukupno": len(items)}
