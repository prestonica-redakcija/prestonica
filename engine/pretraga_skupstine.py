"""Stranica „Ko je šta rekao u Skupštini“ (skupstina-pretraga.html): pretraga izgovorenog, sa tačnim trenutkom u snimku.

Daniel, 28.12.2026: nova sednica ulazi u pretragu tek kad on potvrdi ko govori. Zato svaka sednica ima svoj fajl
data/skupstina-pretraga/<id>.json, a bez polja `potvrdjeno` (datum potvrde) se ne prikazuje. Fajl pravi tools/skupstina_pretraga/.

Sednica: id, datum, naziv, kratko, yt (YouTube id snimka koji se pušta), izvor (nas | skupstina), do (trajanje u s),
sprajt ([fajl, redova], neobavezno), potvrdjeno, izjave [{g: ključ govornika, od, do, ok, w: [[reč, sekunda od početka izjave]], sl}].
Vremena su vremena YouTube snimka. `ok` = dva nezavisna prepisa se slažu; bez toga uz izjavu stoji upozorenje.
Govornici: data/skupstina-pretraga/govornici.json {ključ: {ime, uloga, foto?, nep?}}; nep = ime nije potvrđeno.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
from datetime import date
from pathlib import Path

from . import tisina
from .videoteka import _MESECI_G, trajanje

log = logging.getLogger("prestonica")

STRANA = "skupstina-pretraga.html"
DIR = "skupstina-pretraga"
ODMAH = 12      # toliko najnovijih sednica se učitava odmah; starije na dugme, da telefon ne vuče celu arhivu


def _greska(s: dict, gov: dict) -> str:
    """Prazno ako je sednica ispravna, inače razlog zašto se ne prikazuje."""
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(s.get("potvrdjeno") or "")):
        return "čeka potvrdu govornika"
    for k in ("id", "datum", "naziv", "kratko", "do"):
        if not s.get(k):
            return f"nema polja {k}"
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", str(s.get("yt") or "")):
        return "nema YouTube snimka"
    if not s.get("izjave"):
        return "nema izjava"
    for x in s["izjave"]:
        if x.get("g") not in gov:
            return f"nepoznat govornik {x.get('g')}"
        if not x.get("w"):
            return "prazna izjava"
        if x.get("ok") and gov[x["g"]].get("nep"):
            return f"izjava bez potvrđenog imena označena kao sigurna ({x['g']})"
    return ""


def ucitaj(root: Path) -> tuple[list[dict], dict]:
    """(potvrđene i ispravne sednice, najnovija prva; govornici). Neispravna sednica se preskače, ostale ostaju."""
    d = Path(root) / "data" / DIR
    if not (d / "govornici.json").exists():
        return [], {}
    gov = json.loads((d / "govornici.json").read_text(encoding="utf-8"))
    sednice = []
    for f in sorted(d.glob("*.json")):
        if f.name == "govornici.json":
            continue
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
            razlog = _greska(s, gov)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            s, razlog = {}, f"neispravan fajl: {e}"
        if razlog:
            log.warning("pretraga Skupštine: %s se ne prikazuje, %s", f.name, razlog)
            continue
        sednice.append(s)
    sednice.sort(key=lambda s: (s["datum"], s["id"]), reverse=True)
    return sednice, gov


def _hes(src: Path, out: Path, ime: str) -> str:
    """Kopija fajla sa otiskom u imenu, da pregledač posle izmene ne uzme staru verziju. Vraća putanju od korena sajta."""
    t = src.read_bytes()
    p = Path(ime)
    put = f"{DIR}/{p.stem}.{hashlib.md5(t).hexdigest()[:10]}{p.suffix}"
    (out / DIR).mkdir(parents=True, exist_ok=True)
    (out / put).write_bytes(t)
    return put


def napravi(render, out: Path, root: Path) -> bool:
    root = Path(root)
    sednice, gov = ucitaj(root)
    if not sednice:
        return False
    if tisina.aktivna():      # izjave stranaka u izbornoj tišini se ne prikazuju ni kroz pretragu
        render(STRANA, STRANA, active="skupstina", title="Ko je šta rekao u Skupštini", tisina=True, noindex=True)
        return True
    slike = root / "static" / DIR
    st = root / "static"
    prisutni = {x["g"] for s in sednice for x in s["izjave"]}
    govornici = {}
    for k in sorted(prisutni):
        g = {p: gov[k][p] for p in ("ime", "uloga", "nep") if gov[k].get(p)}
        if gov[k].get("foto") and (slike / gov[k]["foto"]).exists():
            g["foto"] = _hes(slike / gov[k]["foto"], out, gov[k]["foto"])
        govornici[k] = g
    spisak, pregled = [], []
    for s in sednice:
        o = {k: s[k] for k in ("id", "datum", "naziv", "kratko", "yt", "do")}
        o["izvor"] = s.get("izvor", "nas")
        if s.get("sprajt") and (slike / s["sprajt"][0]).exists():
            o["sprajt"] = [_hes(slike / s["sprajt"][0], out, s["sprajt"][0]), s["sprajt"][1]]
        telo = json.dumps(s["izjave"], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        o["f"] = f"{DIR}/{s['id']}.{hashlib.md5(telo).hexdigest()[:10]}.json"
        (out / DIR).mkdir(parents=True, exist_ok=True)
        (out / o["f"]).write_bytes(telo)
        spisak.append(o)
        dan = date.fromisoformat(s["datum"])
        imena = list(dict.fromkeys(gov[x["g"]]["ime"] for x in s["izjave"] if not gov[x["g"]].get("nep")))
        pregled.append({"naziv": s["naziv"], "napomena": s.get("napomena", ""), "datum": f"{dan.day}. {_MESECI_G[dan.month - 1]} {dan.year}.",
                        "traje": trajanje(s["do"]), "imena": imena})
    render(STRANA, STRANA, active="skupstina", title="Ko je šta rekao u Skupštini", tisina=False, sednice=pregled,
           podaci={"sednice": spisak, "govornici": govornici, "odmah": ODMAH},
           sp_css=_hes(st / "skupstina-pretraga.css", out, "pretraga.css"), sp_js=_hes(st / "skupstina-pretraga.js", out, "pretraga.js"))
    return True
