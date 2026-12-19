"""Stranica Skupština: zvanični prenos sednica i izbor vesti, objava i snimaka o parlamentu.

Glavni snimak: kad Skupština emituje uživo, prenos uživo; kad ne emituje, poslednji snimak
sa zvaničnog YouTube kanala Skupštine (@ParlamentSrbija). Prenos se prepoznaje preko stranice /live
kanala, a potvrđuje preko YouTube API-ja kad postoji ključ.
"""
from __future__ import annotations

import logging
import re

import requests

from datetime import datetime

from .util import now_utc

log = logging.getLogger("prestonica")

IZVOR = "https://www.videonet.co.rs/nsrsZasedanje1l.htm"   # stara stranica prenosa (od decembra 2026 često ne radi)
NASLOV = "https://www.videonet.co.rs/nsrsSvi.htm"
# Zvanični YouTube kanal Narodne skupštine Republike Srbije (youtube.com/@ParlamentSrbija).
# Pažnja: @NarodnaskupstinaRS je kanal Narodne skupštine Republike Srpske, ne Srbije.
KANAL = "UCghngrfQwzJ4aaPZ-UgNIZQ"
UA = {"User-Agent": "Mozilla/5.0 (compatible; PrestonicaBot/1.0; +https://prestonica.rs)"}

_DA = re.compile(r"skup[sš]tin|poslani[kcč]|poslanik|poslanic|parlament", re.I)
_NE = re.compile(r"skup[sš]tin\w*\s+(grada|op[sš]tine|akcionara|stanara|vojvodine|crne gore|kosova|republike srpske)|"
                 r"(gradsk|op[sš]tinsk|generaln|evropsk|pokrajinsk)\w*\s+(skup[sš]tin|parlament)|"
                 r"evropsk\w+\s+parlament|parlament\w*\s+(evropske unije|eu\b)", re.I)
_JAKO = re.compile(r"skup[sš]tin\w*\s+srbije|narodn\w+\s+skup[sš]tin|narodn\w+\s+poslani|poslani[cč]k\w+\s+(grup|klub)|"
                   r"sednic\w+\s+skup[sš]tine|predsedni\w+\s+skup[sš]tine|u\s+skup[sš]tini|dom\w*\s+narodne", re.I)


def _yt(html: str) -> str:
    m = re.search(r"youtube(?:-nocookie)?\.com/embed/([A-Za-z0-9_-]{11})", html or "")
    return m.group(1) if m else ""


def _lat(s: str) -> str:
    cir = "абвгдђежзијклљмнњопрстћуфхцчџшАБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШ"
    lat = ["a", "b", "v", "g", "d", "đ", "e", "ž", "z", "i", "j", "k", "l", "lj", "m", "n", "nj", "o", "p", "r", "s", "t", "ć", "u", "f", "h", "c", "č", "dž", "š",
           "A", "B", "V", "G", "D", "Đ", "E", "Ž", "Z", "I", "J", "K", "L", "Lj", "M", "N", "Nj", "O", "P", "R", "S", "T", "Ć", "U", "F", "H", "C", "Č", "Dž", "Š"]
    return "".join(lat[cir.index(c)] if c in cir else c for c in s)


def _mladje(kada: str | None, sati: float) -> bool:
    """Da li je vremenska oznaka mlađa od zadatog broja sati."""
    if not kada:
        return False
    try:
        t = datetime.fromisoformat(str(kada).replace("Z", "+00:00"))
    except Exception:
        return False
    return (now_utc() - t).total_seconds() < sati * 3600


def _kanal_uzivo(cid: str) -> tuple[str, str]:
    """Da li kanal upravo emituje uživo: čita javnu stranicu /live kanala (bez API ključa i bez kvote).
    Vraća (id snimka, naslov) dok traje prenos, inače ("", "")."""
    try:
        r = requests.get(f"https://www.youtube.com/channel/{cid}/live",
                         headers=dict(UA, **{"Accept-Language": "sr,en;q=0.5"}),
                         cookies={"CONSENT": "YES+cb", "SOCS": "CAI"}, timeout=15)
        html = r.text or ""
    except Exception as e:
        log.info("Skupština: stranica /live kanala nije dostupna: %s", e)
        return "", ""
    if '"isLiveNow":true' not in html:
        return "", ""
    m = re.search(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})"', html) \
        or re.search(r'"videoDetails":\{"videoId":"([A-Za-z0-9_-]{11})"', html)
    if not m:
        return "", ""
    t = re.search(r'<meta name="title" content="([^"]*)"', html)
    return m.group(1), _lat(t.group(1)).strip() if t else ""


def _videonet() -> str:
    try:
        r = requests.get(IZVOR, headers=UA, timeout=15)
        r.raise_for_status()
        return _yt(r.text)
    except Exception as e:
        log.info("Skupština: stara stranica prenosa nije dostupna: %s", e)
        return ""


def _velikim(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def _zapamti_snimke(state: dict, snimci: list[dict]) -> None:
    """Pamti zvanične snimke Skupštine iz poslednjih 7 dana (state['skupstina_snimci']).

    Iz ovog spiska članci dobijaju ceo snimak događaja (sednica, konferencija) na dnu teksta."""
    staro = {v["id"]: v for v in state.get("skupstina_snimci") or []}
    for v in snimci:
        staro[v["id"]] = {"id": v["id"], "naslov": _velikim(v.get("naslov", ""))[:160], "published": v.get("published", ""),
                          "kanal": "Narodna skupština Srbije", "zvanicno": True, "opis": (v.get("opis") or "")[:300]}
    sve = [v for v in staro.values() if _mladje(v.get("published"), 24 * 7)]
    sve.sort(key=lambda v: v.get("published", ""), reverse=True)
    state["skupstina_snimci"] = sve[:80]


def osvezi(cfg, state: dict) -> None:
    """Upisuje u state['skupstina'] šta stranica Skupština prikazuje kao glavnu vest.

    Pravilo (Daniel, 8.12.2026): kad Skupština emituje uživo, odmah ide prenos uživo;
    kad nema prenosa, ide poslednji snimak koji je Skupština objavila na svom kanalu."""
    from . import fetch

    sk = state.setdefault("skupstina", {})
    snimci = fetch.fetch_nas_kanal(KANAL, limit=15)        # RSS zvaničnog kanala, bez kvote
    _zapamti_snimke(state, snimci)
    uz_id, uz_naslov = _kanal_uzivo(KANAL)
    stari = _videonet()

    ids = list(dict.fromkeys([x for x in [uz_id, stari] if x] + [v["id"] for v in snimci]))
    st = {}
    try:
        st = fetch.live_status(ids)                          # 1 jedinica kvote, samo ako postoji API ključ
    except Exception as e:
        log.info("Skupština: status prenosa nije proveren: %s", e)

    live_id = next((i for i in ids if (st.get(i) or {}).get("live") == "live"), "")
    if not live_id and uz_id and uz_id not in st:
        live_id = uz_id                                       # API nije dostupan: važi stranica /live kanala
    if not live_id and not st and sk.get("live") == "live" and _mladje(sk.get("uzivo_t"), 2) \
            and sk.get("yt") and fetch.video_dostupan(sk["yt"]):
        # provera nije uspela ni na jedan način: prenos važi kao uživo najviše dva sata od poslednje potvrde
        live_id = sk["yt"]

    naslovi = {v["id"]: v["naslov"] for v in snimci}
    if live_id:
        naslov = _velikim(naslovi.get(live_id) or uz_naslov or (sk.get("naslov") if sk.get("yt") == live_id else ""))
        sk.update({"yt": live_id, "live": "live", "naslov": naslov[:160], "nedostupan": False,
                   "vrsta": "uzivo", "provereno": now_utc().isoformat()})
        sk["uzivo_t"] = now_utc().isoformat()   # kad je prenos poslednji put viđen uživo (naslovna ističe Skupštinu tog dana)
        log.info("Skupština: UŽIVO %s", live_id)
        return

    # Nema prenosa: poslednji objavljeni snimak sa kanala (bez najavljenih i nedostupnih)
    poslednji = None
    for v in snimci[:6]:
        if (st.get(v["id"]) or {}).get("live") in ("upcoming", "live"):
            continue
        if fetch.video_dostupan(v["id"]):
            poslednji = v
            break
    if poslednji:
        sk.update({"yt": poslednji["id"], "live": "none", "naslov": _velikim(poslednji["naslov"])[:160],
                   "objavljen": poslednji.get("published", ""), "nedostupan": False, "vrsta": "snimak"})
    else:
        # RSS kanala nije odgovorio: zadržava se ono što je već bilo, uz proveru da snimak još postoji
        sk["live"] = "none"
        if sk.get("yt"):
            sk["nedostupan"] = not fetch.video_dostupan(sk["yt"])
    sk["provereno"] = now_utc().isoformat()
    log.info("Skupština: nema prenosa, glavni snimak %s", sk.get("yt"))


def o_skupstini(tekst: str) -> bool:
    t = tekst or ""
    if _JAKO.search(t):
        return True
    return bool(_DA.search(t)) and not _NE.search(t)


def izbor(visible: list[dict], xposts: list[dict], videos: list[dict]) -> dict:
    def vest(a: dict) -> bool:
        t = " ".join([a.get("headline", ""), a.get("lead", ""), " ".join(a.get("tags", []) or [])])
        if _NE.search(a.get("headline", "")):
            return False
        return bool(_JAKO.search(t)) if a.get("section") == "svet" else o_skupstini(t)
    vesti = [a for a in visible if vest(a)]
    objave = [p for p in xposts if o_skupstini(p.get("text", ""))]
    snimci = [v for v in videos if o_skupstini(" ".join([v.get("_h", ""), v.get("title", ""), " ".join(v.get("oznake", []) or [])]))]
    # Skupština briše svoje prenose sa kanala posle sednice, pa su naši snimci
    # jedini trajni zapis. Zato idu odvojeno i ispred tuđih.
    nasi = [v for v in snimci if v.get("nas")]
    tudji = [v for v in snimci if not v.get("nas")]
    return {"vesti": vesti, "objave": objave, "snimci": tudji, "nasi": nasi}
