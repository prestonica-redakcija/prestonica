"""Objave portala na nalogu @Prestonicars na mreži X (zvanični X API, korisnički ključevi OAuth 1.0a).

Bez sva četiri ključa (X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET) ništa se ne objavljuje.
Pravila (config/portal.yaml, x_objave): najviše jedna objava po osvežavanju, razmak između objava,
dnevni maksimum, tihi sati noću, samo važne vesti i sve autorske analize.
Pravilo vlasnika i Grok Bota (9.12.2026): link NIKAD ne ide u glavnu objavu. Glavna objava sama nosi vest
(kartica ili slika uz nju), a link na prestonica.rs ide u prvi odgovor na sopstvenu objavu, uz SVAKU objavu:
tekstove, snimke i ankete. Tako X ne smanjuje doseg glavne objave.
Objavljuju se samo tekstovi iz ranijih osvežavanja, da bi stranica već bila na sajtu kad X učita pregled linka.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from . import tisina
from .util import age_hours

log = logging.getLogger("prestonica")
API = "https://api.x.com/2"
KEYS = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")


def _auth():
    vals = [os.environ.get(k, "") for k in KEYS]
    if not all(vals):
        return None
    from requests_oauthlib import OAuth1
    return OAuth1(*vals)


def _xlen(s: str) -> int:
    """Dužina po pravilima X-a: linkovi se računaju kao 23 znaka."""
    n = 0
    for w in s.split(" "):
        n += 23 if w.startswith("http") else len(w)
    return n + s.count(" ")


def _cut(s: str, room: int) -> str:
    s = " ".join(str(s).split())
    if len(s) <= room:
        return s
    for end in (". ", "? ", "! "):
        i = s.rfind(end, 0, room)
        if i > room * 0.5:
            return s[:i + 1]
    return s[:room - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def text_for(a: dict, url: str | None) -> str:
    head = " ".join(str(a["headline"]).split())
    if not head.endswith((".", "?", "!", "…")):
        head += "."
    lead = str(a.get("lead", ""))
    parts = [("Analiza | " if a.get("kind") == "analiza" else "") + head]
    room = 275 - _xlen(parts[0]) - (25 if url else 0) - 2
    if room > 60 and lead:
        parts.append(_cut(lead, room))
    if url:
        parts.append(url)
    return "\n\n".join(parts)


def _jedan_izvor(a: dict) -> str | None:
    """Ime izvora kad tekst ima samo jedan izvor (Grok Bot, 9.12.2026: takva objava to mora da kaže)."""
    imena = {str(s.get("name") or "").strip() for s in (a.get("sources") or []) if s.get("name")}
    return next(iter(imena)) if len(imena) == 1 else None


def oznake_red(tekst: str, oc: dict | None) -> str:
    """Heštagovi (i @pominjanja, ako su uključena) za ličnosti i ustanove iz vesti (config/oznake.yaml).
    Daniel 16.12.2026: svaka objava označava koga pominje. Podrazumevano 2 heštaga i bez @pominjanja:
    automatska @pominjanja tuđih naloga X tretira kao spam (pravila automatizacije), pa ih uključuje
    samo x_objave.oznake.pominjanja > 0."""
    oz = (oc or {}).get("oznake") or {}
    if not oz.get("ukljuceno", True):
        return ""
    try:
        from . import oznake
        return oznake.za_x(tekst, hes=int(oz.get("hestagovi", 2)), pominjanja=int(oz.get("pominjanja", 0)))
    except Exception as e:
        log.warning("X objave: oznake: %s", e)
        return ""


def _sa_oznakama(telo: str, izvor: str, oc: dict | None, limit: int = 280) -> str:
    red = oznake_red(izvor, oc)
    if not red:
        return telo
    if _xlen(telo) + 2 + _xlen(red) <= limit:
        return telo + "\n\n" + red
    # manje oznaka umesto skraćivanja vesti
    delovi = red.split()
    while delovi and _xlen(telo) + 2 + _xlen(" ".join(delovi)) > limit:
        delovi.pop()
    return telo + "\n\n" + " ".join(delovi) if delovi else telo


def text_b(a: dict, oc: dict | None = None) -> str:
    """Stil B (Grok Bot, 9.12.2026): objava sama nosi vest, bez linka i bez prefiksa.
    Prva rečenica je vest (kuka), zatim ključne činjenice iz uvoda, ukupno do 280 znakova.
    Kad tekst ima jedan izvor, objava to kaže ("prema <izvor>").
    Na kraju red sa oznakama ličnosti i ustanova iz vesti (oznake_red); uvod se za njega skraćuje do 60 znakova."""
    telo = _text_b(a, rezerva=_xlen(oznake_red(_izvor_oznaka(a), oc)) + 2 if oc is not None else 0)
    return _sa_oznakama(telo, _izvor_oznaka(a), oc) if oc is not None else telo


def _izvor_oznaka(a: dict) -> str:
    return " ".join(str(a.get(k) or "") for k in ("headline", "lead", "rubrika"))


def _text_b(a: dict, rezerva: int = 0) -> str:
    head = " ".join(str(a["headline"]).split())
    if not head.endswith((".", "?", "!", "…")):
        head += "."
    lead = " ".join(str(a.get("lead", "")).split())
    izvor = _jedan_izvor(a)
    tail = ""
    if izvor and izvor.lower() not in (head + " " + lead).lower():
        tail = f" (prema {izvor})"
    room = 278 - len(head) - 2 - len(tail)
    if rezerva and room - rezerva > 60:
        room -= rezerva
    if room > 60 and lead:
        body = _cut(lead, room)
        return head + "\n\n" + body + tail
    return (head[:-1] + tail + ".") if tail else head


def _stil(oc: dict, imp: int, day: list) -> str:
    """A = stari stil (link u objavi), B = novi stil (link u prvom odgovoru).
    U režimu "test" stilovi se smenjuju (X test Grok Bota, 9. do 16.12.2026); udarne vesti idu u stilu A."""
    mode = str(oc.get("stil", "A")).upper()
    if mode in ("A", "B"):
        return mode
    if imp >= int(oc.get("hitno_od_vaznosti", 99)):
        return "A"
    na = sum(1 for h in day if h.get("stil") == "A")
    nb = sum(1 for h in day if h.get("stil") == "B")
    return "B" if nb <= na else "A"


def _upload(png: bytes, auth, mime: str = "image/png") -> str | None:
    ime = "kartica.png" if mime == "image/png" else "slika.jpg"
    try:
        r = requests.post(f"{API}/media/upload", auth=auth, timeout=60,
                          files={"media": (ime, png, mime)},
                          data={"media_category": "tweet_image", "media_type": mime})
        d = r.json()
        mid = (d.get("data") or {}).get("id") or d.get("media_id_string")
        if not mid:
            log.warning("X objave: slika nije otpremljena (v2): %s %s", r.status_code, str(d)[:300])
            r = requests.post("https://upload.twitter.com/1.1/media/upload.json", auth=auth, timeout=60,
                              files={"media": (ime, png, mime)})
            mid = (r.json() if r.content else {}).get("media_id_string")
            if not mid:
                log.warning("X objave: slika nije otpremljena (v1.1): %s %s", r.status_code, r.text[:200])
        return mid
    except Exception as e:
        log.warning("X objave: slika: %s", e)
        return None



def _odgovor_link(tid: str, uvod: str, url: str, auth) -> str | None:
    """Link ide u prvi odgovor na sopstvenu objavu (Grok Bot i vlasnik, 9.12.2026)."""
    try:
        time.sleep(2)
        r2 = requests.post(f"{API}/tweets", auth=auth, timeout=30,
                           json={"text": f"{uvod} {url}", "reply": {"in_reply_to_tweet_id": tid}})
        odg = ((r2.json() or {}).get("data") or {}).get("id")
        if not odg:
            log.warning("X objave: odgovor sa linkom odbijen: %s %s", r2.status_code, r2.text[:300])
        return odg
    except Exception as e:
        log.warning("X objave: odgovor sa linkom: %s", e)
        return None


def _vrsta(h: dict) -> str:
    i = str(h.get("id", ""))
    return "video" if i.startswith("video:") else ("anketa" if i.startswith("anketa:") else "tekst")


def _account_ok(cfg, st: dict, auth) -> bool:
    """Ključevi moraju pripadati nalogu portala (x.pratilac), nikad nekom drugom nalogu."""
    want = str((cfg.portal.get("x") or {}).get("pratilac", "Prestonicars")).lstrip("@").lower()
    if time.time() - st.get("nalog_t", 0) > 86400 or st.get("nalog", "").lower() != want:
        try:
            r = requests.get(f"{API}/users/me", auth=auth, timeout=20)
            st["nalog"] = ((r.json().get("data") or {}).get("username") or "") if r.status_code == 200 else ""
            st["nalog_t"] = time.time()
        except Exception as e:
            log.warning("X objave: provera naloga: %s", e)
            return False
    if st.get("nalog", "").lower() != want:
        log.warning("X objave: ključevi pripadaju nalogu @%s, a ne @%s; ništa se ne objavljuje", st.get("nalog") or "?", want)
        st["nalog_t"] = 0
        return False
    return True


_STOP = set("i u na za od do sa se je da su o po iz ka kod ili a ali ne nije bi biti će što koji koja koje kao posle pre zbog".split())


def _words(a: dict) -> set[str]:
    from .util import fold
    return {w for w in fold(a.get("headline", "")).replace(":", " ").replace(",", " ").replace(".", " ").split() if len(w) > 3 and w not in _STOP}


def _similar(a: dict, b: dict) -> bool:
    """Ista priča: zajedničke oznake ili ličnosti, ili veliko preklapanje reči u naslovu."""
    from .util import fold
    ta = {fold(t) for t in a.get("tags", [])} | {fold(p) for p in a.get("people", [])}
    tb = {fold(t) for t in b.get("tags", [])} | {fold(p) for p in b.get("people", [])}
    if len(ta & tb) >= 2:
        return True
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.3


def post_poll(cfg, state: dict, p: dict) -> str | None:
    """Ista anketa i na X-u (X anketa: do 4 odgovora, do 25 znakova), sa linkom ka glasanju na portalu."""
    oc = cfg.portal.get("x_objave") or {}
    if not oc.get("ukljuceno", False) or not oc.get("ankete", True):
        return None
    auth = _auth()
    if auth is None:
        return None
    st = state.setdefault("x_objave", {})
    if not _account_ok(cfg, st, auth):
        return None
    done = st.setdefault("ankete", {})
    if p["id"] in done:
        return done[p["id"]]
    opts = [o if len(o) <= 25 else o[:24].rstrip() + "…" for o in p["opcije"][:4]]
    domain = cfg.portal.get("domen") or "prestonica.rs"
    eyebrow = "Pitanje dana" if p.get("izvor") == "dnevna" else "Anketa"
    text = _sa_oznakama(f"{eyebrow}: {p['pitanje']}", p["pitanje"], oc)
    url = f"https://{domain}/ankete.html"
    try:
        from datetime import datetime as _dt
        mins = int((_dt.fromisoformat(p["kraj"]) - _dt.fromisoformat(p["start"])).total_seconds() // 60)
    except Exception:
        mins = 1440
    body = {"text": text, "poll": {"options": opts, "duration_minutes": max(5, min(mins, 10080))}}
    try:
        r = requests.post(f"{API}/tweets", json=body, auth=auth, timeout=30)
        tid = ((r.json() or {}).get("data") or {}).get("id")
    except Exception as e:
        log.warning("X anketa: %s", e)
        return None
    if not tid:
        log.warning("X anketa odbijena: %s %s", r.status_code, r.text[:300])
        return None
    done[p["id"]] = tid
    odg = _odgovor_link(tid, "Glasajte i na portalu:", url, auth)
    st.setdefault("istorija", []).append({"t": time.time(), "id": "anketa:" + p["id"], "x": tid, "link": bool(odg),
                                          "stil": "B", **({"odgovor": odg} if odg else {})})
    log.info("X anketa objavljena: %s", tid)
    return tid

def post_video(cfg, state: dict, videos: list[dict]) -> int:
    """Naši snimci na X: glavna objava bez linka (naslov, opis i sličica snimka), a link ka našoj
    stranici gde se snimak gleda ide u prvi odgovor. Nikada ka YouTube-u. Sednice vode na stranu
    Skupštine, ostali snimci na svoju stranu. Snimci imaju svoju dnevnu kvotu (video_dnevno),
    da ne bi pojeli mesta tekstovima (9.12.2026: snimci su popunili kvotu i tekstovi nisu izlazili 15 sati)."""
    oc = cfg.portal.get("x_objave") or {}
    if not oc.get("ukljuceno", False):
        return 0
    auth = _auth()
    if auth is None:
        return 0
    domain = cfg.portal.get("domen") or "prestonica.rs"
    st = state.setdefault("x_objave", {})
    done = set(st.setdefault("objavljeno", []))
    hist = st.setdefault("istorija", [])
    from . import skupstina as _sk
    vid = st.get("video_vidjen") or {}
    st["video_vidjen"] = {k: t for k, t in vid.items() if time.time() - t < 3 * 86400}

    ponovljeni = set(((cfg.portal.get("nas_kanal") or {}).get("zamenjeni") or {}).values())   # ispravljena verzija nije nova objava
    n = 0
    sad = time.time()
    vdan = sum(1 for h in hist if _vrsta(h) == "video" and sad - h["t"] < 86400)
    for v in videos:
        if vdan + n >= int(oc.get("video_dnevno", 3)):
            break
        if not v.get("nas") or not v.get("slug") or v["id"] in ponovljeni or tisina.snimak_zabranjen(v):
            continue
        kljuc = "video:" + v["id"]
        if kljuc in done or age_hours(v["published"]) > 24:
            continue
        # stranica snimka nastaje u ovom osvežavanju i izlazi na sajt tek posle objave na X-u, pa je X-ov
        # čitač linka dobijao 404 i pamtio objavu bez pregleda (Grok Bot, 9.12.2026). Zato snimak ide na X
        # tek kad ga je videlo neko ranije osvežavanje, kao i tekstovi.
        vidjen = st.setdefault("video_vidjen", {})
        if v["id"] not in vidjen:
            vidjen[v["id"]] = time.time()
            continue
        if time.time() - vidjen[v["id"]] < 20 * 60:
            continue
        sednica = _sk.o_skupstini(" ".join([v.get("naslov", ""), v.get("title", "")]))
        url = (f"https://{domain}/skupstina.html" if sednica
               else f"https://{domain}/video/{v['slug']}.html")
        import re as _re
        naslov = " ".join(str(v.get("naslov") or "").split())
        # bez prefiksa "Dnevnik |", "Prestonica |" (Grok Bot, 9.12.2026: naslov se ponavljao dvaput)
        naslov = _re.sub(r"^(?:(?:dnevnik|prestonica|skup[sš]tina danas)\s*[|:]\s*)+", "", naslov, flags=_re.I).strip() or naslov
        glava = naslov if naslov.endswith((".", "?", "!", "…")) else naslov + "."
        prostor = 278 - len(glava) - 2
        delovi = [glava]
        opis = _re.sub(r"^(?:(?:dnevnik|prestonica|skup[sš]tina danas)\s*[|:]\s*)+", "", " ".join(str(v.get("opis") or "").split()), flags=_re.I)
        if opis.rstrip(".") == naslov.rstrip("."):
            # opis je često isti kao naslov; tada vest nosi prvi pravi pasus iz teksta snimka
            opis = next((" ".join(str(t).split()) for t in (v.get("tekst") or [])
                         if str(t).strip().rstrip(".") != naslov.rstrip(".")), "")
        if prostor > 60 and opis and opis.rstrip(".") != naslov.rstrip("."):
            delovi.append(_cut(opis, prostor))
        telo = {"text": _sa_oznakama("\n\n".join(delovi), " ".join([naslov, opis]), oc)}
        if v.get("thumb"):
            try:
                rt = requests.get(v["thumb"], timeout=20)
                if rt.status_code == 200 and rt.content:
                    mid = _upload(rt.content, auth, "image/jpeg")
                    if mid:
                        telo["media"] = {"media_ids": [mid]}
            except Exception as e:
                log.warning("X objave: sličica snimka: %s", e)
        try:
            r = requests.post(f"{API}/tweets", json=telo, auth=auth, timeout=30)
            d = r.json()
        except Exception as e:
            log.warning("X objave: snimak: %s", e)
            continue
        tid = (d.get("data") or {}).get("id")
        if not tid:
            log.warning("X objave: snimak odbijen: %s %s", r.status_code, str(d)[:300])
            if r.status_code in (400, 403):
                st["objavljeno"] = (st["objavljeno"] + [kljuc])[-2000:]
            continue
        st["objavljeno"] = (st["objavljeno"] + [kljuc])[-2000:]
        odg = _odgovor_link(tid, "Pogledajte snimak:", url, auth)
        hist.append({"t": time.time(), "id": kljuc, "x": tid, "link": bool(odg), "stil": "B",
                     **({"odgovor": odg} if odg else {})})
        log.info("X objave: snimak objavljen %s, link u odgovoru %s -> %s", tid, odg, url)
        n += 1
    return n


def run(cfg, state: dict, articles: list[dict], run_start: float) -> int:
    oc = cfg.portal.get("x_objave") or {}
    if not oc.get("ukljuceno", False):
        return 0
    auth = _auth()
    if auth is None:
        log.info("X objave: nema ključeva naloga, preskačem")
        return 0
    st = state.setdefault("x_objave", {})
    if not _account_ok(cfg, st, auth):
        return 0
    done = set(st.setdefault("objavljeno", []))
    hist = [h for h in st.setdefault("istorija", []) if time.time() - h["t"] < 7 * 86400]
    st["istorija"] = hist
    now = time.time()
    day = [h for h in hist if now - h["t"] < 86400 and _vrsta(h) == "tekst"]
    if len(day) >= int(oc.get("dnevno_najvise", 16)):
        return 0
    hour = datetime.now(ZoneInfo("Europe/Belgrade")).hour
    tiho = oc.get("tiho_od_do", [1, 6])
    # udarne vesti (važnost >= hitno_od_vaznosti) idu odmah: bez razmaka između objava i bez tihih sati
    poslednji_tekst = max((h["t"] for h in hist if _vrsta(h) == "tekst"), default=0)
    samo_hitne = bool(now - poslednji_tekst < float(oc.get("razmak_minuta", 40)) * 60) or bool(tiho and tiho[0] <= hour < tiho[1])
    hitno = int(oc.get("hitno_od_vaznosti", 99))

    prag = int(oc.get("prag_vaznosti", 7))
    max_h = float(oc.get("najstarije_sati", 6))
    domain = cfg.portal.get("domen") or cfg.portal.get("domain") or "prestonica.rs"
    cands = []
    for a in articles:
        if a.get("hidden") or a["id"] in done or tisina.zabranjeno(a) or age_hours(a["published"]) > max_h:
            continue
        # samo tekstovi iz ranijih osvežavanja: stranica je već objavljena na sajtu
        if age_hours(a["published"]) * 3600 < (time.time() - run_start) + 20 * 60:
            continue
        imp = int(a.get("importance") or 0)
        if samo_hitne and imp < hitno:
            continue
        if a.get("kind") == "analiza" or imp >= prag:
            cands.append(a)
    if not cands:
        return 0
    cands.sort(key=lambda a: a["published"], reverse=True)
    cands.sort(key=lambda a: (a.get("kind") != "analiza", -int(a.get("importance") or 0)))
    # raznovrsnost: ista priča (ili veoma slična) ne ide ponovo u prozoru od razmak_teme_sati
    by_id = {a["id"]: a for a in articles}
    win = float(oc.get("razmak_teme_sati", 8)) * 3600
    recent = [by_id[h["id"]] for h in hist if h["id"] in by_id and time.time() - h["t"] < win]
    left = int(oc.get("dnevno_najvise", 16)) - len(day)
    want_n = max(0, min(int(oc.get("po_osvezavanju", 1)), left))
    n_done = 0
    for a in cands:
        if n_done >= want_n:
            break
        if any(_similar(a, b) for b in recent):
            continue
        if _post_one(a, cfg, oc, st, hist, day, auth, domain):
            n_done += 1
            recent.append(a)
            time.sleep(2)
    return n_done


def _post_one(a: dict, cfg, oc: dict, st: dict, hist: list, day: list, auth, domain: str) -> bool:
    links_today = sum(1 for h in day + hist[-50:] if h.get("link") and time.time() - h["t"] < 86400)
    imp = int(a.get("importance") or 0)
    stil = _stil(oc, imp, day)
    # stil B: link uvek u prvom odgovoru, uz svaku objavu (vlasnik, 9.12.2026); stari stil A zadržava kvotu linkova
    link = stil == "B" or ((a.get("kind") == "analiza" or imp >= int(oc.get("link_od_vaznosti", 9)))
                           and links_today < int(oc.get("linkova_dnevno", 4)))
    page = f"https://{domain}/vesti/{a['slug']}.html"
    url = page if (link and stil == "A") else None

    body = {"text": text_b(a, oc) if stil == "B" else _sa_oznakama(text_for(a, url), _izvor_oznaka(a), oc)}
    if stil == "B" or not link or oc.get("kartica_i_uz_link", False):
        from . import kartica_x
        try:
            png = kartica_x.render_b(a, cfg) if stil == "B" else kartica_x.render(a, cfg)
            mid = _upload(png, auth)
        except Exception as e:
            log.warning("X objave: kartica: %s", e)
            mid = None
        if mid:
            body["media"] = {"media_ids": [mid]}
        elif not url:
            return False           # bez kartice i bez linka objava nema smisla
    try:
        r = requests.post(f"{API}/tweets", json=body, auth=auth, timeout=30)
        d = r.json()
    except Exception as e:
        log.warning("X objave: %s", e)
        return False
    tid = (d.get("data") or {}).get("id")
    if not tid:
        log.warning("X objave: objava odbijena: %s %s", r.status_code, str(d)[:300])
        if r.status_code in (400, 403):
            st["objavljeno"].append(a["id"])      # ne pokušavaj istu vest u krug
        return False
    st["objavljeno"] = (st["objavljeno"] + [a["id"]])[-2000:]
    odgovor = None
    if stil == "B" and link:
        # link ide u prvi odgovor na sopstvenu objavu
        uvod = "Analiza:" if a.get("kind") == "analiza" else "Ceo tekst:"
        odgovor = _odgovor_link(tid, uvod, page, auth)
    hist.append({"t": time.time(), "id": a["id"], "x": tid, "link": bool(url or odgovor), "stil": stil,
                 **({"odgovor": odgovor} if odgovor else {})})
    log.info("X objave: objavljeno %s stil %s (%s) %s", tid, stil,
             "link u objavi" if url else ("link u odgovoru" if odgovor else "kartica"), a["headline"][:80])
    return True
