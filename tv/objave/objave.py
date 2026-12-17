"""YouTube objave (Posts, nekadašnji Community) na kanalu @prestonica, potpuno samostalno, i noću.

YouTube Data API nema poziv za objave, pa ih ovaj servis postavlja kroz pravi Chromium (Playwright), sa trajnim
profilom u /data/yt-profil u kome je nalog koji upravlja kanalom prijavljen (jednom, kolačićima iz privatnog prozora:
tajna YT_OBJAVE_COOKIES -> /data/yt-objave-cookies.txt). Saobraćaj ide preko YT_PROXY (kućna ISP adresa).

Raspored (Beograd, OBJAVE_SATI): prvi termin je jutarnji pregled, poslednji večernji pregled, ostali su „tema”.
Za svaki termin:
  1. vesti sa prestonica.rs (search.json) iz poslednjih sati, bez već objavljenih;
  2. naši Shortsovi iz poslednjih 36 h (YouTube Data API), da objava linkuje i Short iste priče;
  3. Claude bira priču i piše tekst samo iz teksta članka (kicker, naslov kartice, do 3 broja iz teksta, 2-4 rečenice);
  4. fotografija: prava fotografija članka (ne Unsplash ilustracija), pa Wikimedia Commons, pa naslovna slika našeg
     Shorta; Claude je pregleda i odbija sve što ne prikazuje mesto, osobu ili događaj iz priče (VIZUAL OBAVEZAN);
  5. kartica 1080x1080 (kartica.py) i objava: slika + tekst + link na članak (+ Short).
Stanje i istorija: /data/objave/stanje.json, kartice i snimci ekrana grešaka u /data/objave/.
Ručno (u kontejneru):  python3 -m objave.objave proba     -> napravi karticu i tekst za sledeći termin, ne objavljuje
                       python3 -m objave.objave sada [tema|jutro|vece]  -> objavi odmah
                       python3 -m objave.objave prijava   -> samo proveri da li je nalog prijavljen
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dnevnik as DN                     # noqa: E402  (commons, clanak, PROXY, rss iz API-ja)
from objave import kartica               # noqa: E402

log = logging.getLogger("tv.objave")
BG = ZoneInfo("Europe/Belgrade")
PODACI = Path(os.environ.get("PODACI", "/data"))
DIR = PODACI / "objave"
STANJE = DIR / "stanje.json"
PROFIL = PODACI / "yt-profil"
KOLACICI = PODACI / "yt-objave-cookies.txt"
KANAL = os.environ.get("OBJAVE_KANAL", "UCKInhDx-3Ps_glyGA5s_LiQ")          # @prestonica
SATI = [s.strip() for s in os.environ.get("OBJAVE_SATI", "08:00,11:00,14:00,17:30,20:30").split(",") if s.strip()]
MODEL = os.environ.get("OBJAVE_MODEL", "claude-sonnet-5-5")
KASNI_MIN = int(os.environ.get("OBJAVE_KASNI_MIN", "45"))   # termin propušten više od ovoga se preskače
UKLJUCENO = os.environ.get("OBJAVE", "1") not in ("0", "ne", "")
# Zaštita naloga i kanala (Daniel 17.12.: „sa robotom, ali pametno, zaštiti nas što više”)
MAKS_DNEVNO = int(os.environ.get("OBJAVE_MAKS", "5"))          # nikad više objava u danu, šta god piše u OBJAVE_SATI
RAZMAK_MIN = int(os.environ.get("OBJAVE_RAZMAK_MIN", "90"))    # najmanji razmak između dve objave
POMAK_MIN = int(os.environ.get("OBJAVE_POMAK_MIN", "12"))      # nasumični pomak termina 0-12 min, svaki dan drugačiji
POKUSAJA = 2                                                    # po terminu; posle toga termin se preskače
# Znaci da Google traži dodatnu proveru: tada robot staje i ništa ne pokušava dok ne dobije novu prijavu
PROVERA = re.compile(r"verify it.?s you|confirm it.?s you|unusual (traffic|activity)|captcha|not a robot|"
                     r"couldn.?t sign you in", re.I)
UA = {"User-Agent": "PrestonicaTV/1.0 (https://prestonica.rs; redakcija)"}
SAJT = "https://prestonica.rs/"


# ---------------------------------------------------------------- stanje

def stanje() -> dict:
    try:
        return json.loads(STANJE.read_text())
    except Exception:
        return {"termini": {}, "objavljeno": [], "prijava": None}


def sacuvaj(s: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    s["objavljeno"] = s.get("objavljeno", [])[-300:]
    tmp = STANJE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1))
    tmp.replace(STANJE)


def vrsta_termina(hhmm: str) -> str:
    if hhmm == SATI[0]:
        return "jutro"
    if hhmm == SATI[-1] and len(SATI) > 2:
        return "vece"
    return "tema"


# ---------------------------------------------------------------- izvori

def vesti(sati: float, vec: set[str]) -> list[dict]:
    d = requests.get(SAJT + "search.json", headers=UA, timeout=60).json()
    granica = datetime.now(timezone.utc) - timedelta(hours=sati)
    out = []
    for a in d:
        u = a.get("u") or ""
        if not (u.startswith("vesti/") or u.startswith("analiza")) or u in vec:
            continue
        try:
            t = datetime.fromisoformat(str(a.get("d")).replace("Z", "+00:00"))
            t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if t >= granica:
            out.append(dict(a, _t=t))
    out.sort(key=lambda x: x["_t"], reverse=True)
    return out[:60]


def nasi_shortsovi(sati: int = 36) -> list[dict]:
    """Snimci kanala @prestonica iz poslednjih sati (naslov, id), preko istog RSS/API puta kao Dnevnik."""
    import xml.etree.ElementTree as ET
    try:
        x = DN.rss_xml(KANAL)
        if not x:
            return []
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        granica = datetime.now(timezone.utc) - timedelta(hours=sati)
        out = []
        for e in ET.fromstring(x).findall("a:entry", ns):
            vid = e.findtext("yt:videoId", "", ns)
            pub = e.findtext("a:published", "", ns)
            try:
                if datetime.fromisoformat(pub) < granica:
                    continue
            except ValueError:
                pass
            out.append({"id": vid, "naslov": e.findtext("a:title", "", ns)})
        return out
    except Exception as ex:
        log.info("Shortsovi: %s", ex)
        return []


# ---------------------------------------------------------------- Claude

def claude(sadrzaj, maks: int = 3000) -> dict | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    if isinstance(sadrzaj, str):
        sadrzaj = [{"type": "text", "text": sadrzaj}]
    sadrzaj = sadrzaj + [{"type": "text", "text": "Ceo odgovor predaj isključivo pozivom alata odgovor."}]
    for pokusaj in range(3):
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=180, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": MODEL, "max_tokens": max(maks, 1024), "messages": [{"role": "user", "content": sadrzaj}],
                      "tools": [{"name": "odgovor", "description": "Ceo odgovor, tačno u traženom JSON obliku.",
                                 "input_schema": {"type": "object", "additionalProperties": True}}],
                      "tool_choice": {"type": "auto"}})
            if r.status_code != 200:
                log.info("Claude %s: %s", r.status_code, r.text[:300])
                time.sleep(5 * (pokusaj + 1))
                continue
            for b in r.json().get("content", []):
                if b.get("type") == "tool_use" and isinstance(b.get("input"), dict) and b["input"]:
                    return b["input"]
            t = "".join(b.get("text", "") for b in r.json().get("content", []))
            m = re.search(r"\{.*\}", t, re.S)
            if m:
                return json.loads(m.group(0), strict=False)
        except Exception as ex:
            log.info("Claude: %s", ex)
            time.sleep(5)
    return None


PRAVILA = """Pravila (portal Prestonica, ozbiljan nezavisni medij):
- Piši latinicom, ekavski, kratko i jasno, kao urednik ozbiljnog portala. Bez senzacionalizma, bez emotikona, bez velikih slova za naglasak.
- Koristi ISKLJUČIVO činjenice iz teksta članka koji ti je dat. Ništa ne dodaji iz sopstvenog znanja. Ako članak prenosi drugi medij ("prenosi N1"), zadrži to.
- Imena i funkcije tačno kao u članku. Tvrdnje pripiši onome ko ih je izrekao.
- Brojevi na kartici samo ako stoje u tekstu članka, doslovno (npr. "14" "poginulih").
"""


def izaberi_temu(kandidati: list[dict], shortsovi: list[dict], vrsta: str, nedavno: list[str]) -> dict | None:
    spisak = "\n".join(f"{i}. [{a.get('s')}] {a.get('t')} | {a['_t'].astimezone(BG):%H:%M} | {(a.get('l') or '')[:220]}"
                       for i, a in enumerate(kandidati[:45]))
    sh = "\n".join(f"- {x['id']}: {x['naslov']}" for x in shortsovi[:25]) or "(nema)"
    if vrsta == "tema":
        zadatak = ("Izaberi JEDNU najvažniju priču za objavu na YouTube kanalu (pretplatnici iz Srbije; prednost: Srbija, "
                   "Beograd, politika, društvo, ekonomija; izbegni teme koje su skoro već objavljene, spisak ispod). "
                   "Vrati JSON {\"izbor\": broj}.")
    else:
        zadatak = ("Izaberi 4 najvažnije, međusobno različite priče za " + ("jutarnji" if vrsta == "jutro" else "večernji")
                   + " pregled vesti (prednost Srbija i Beograd, najviše jedna sportska). Prva je glavna. "
                   "Vrati JSON {\"izbor\": [broj, broj, broj, broj]}.")
    odg = claude(f"{zadatak}\n\nNedavno objavljene teme:\n" + "\n".join(nedavno[-12:]) + f"\n\nVesti:\n{spisak}\n\nNaši Shortsovi:\n{sh}", 1500)
    if not odg:
        return None
    izb = odg.get("izbor")
    izb = izb if isinstance(izb, list) else [izb]
    izb = [int(i) for i in izb if str(i).isdigit() and int(i) < len(kandidati)]
    return {"clanci": [kandidati[i] for i in izb]} if izb else None


def napisi(vrsta: str, clanci: list[dict], shortsovi: list[dict]) -> dict | None:
    glavni = clanci[0]
    det = DN.clanak(glavni["u"])
    glavni["_tekst"] = det.get("tekst") or glavni.get("l") or ""
    glavni["_slika"] = det.get("slika") or ""
    glavni["_foto"] = det.get("foto") or ""
    sh = "\n".join(f"- {x['id']}: {x['naslov']}" for x in shortsovi[:25]) or "(nema)"
    if vrsta == "tema":
        oblik = ('{"kicker": "2-4 reči, tema ili mesto, npr. Barič · peti dan", "naslov": "naslov kartice, najviše 75 znakova",'
                 ' "brojevi": [["broj", "kratak opis"]] (0 do 3, samo iz teksta), "tekst": "2-4 rečenice, 50-110 reči",'
                 ' "short": "id Shorta koji je ISTA priča ili null", "hesteg": ["2-3 heštega bez #"],'
                 ' "commons": "2-4 reči za pretragu Wikimedia Commons fotografije mesta, osobe ili institucije iz priče"}')
        izvor = f"Članak: {glavni.get('t')}\n{glavni['_tekst']}"
    else:
        oblik = ('{"kicker": "' + ("JUTARNJI PREGLED" if vrsta == "jutro" else "VEČERNJI PREGLED") + '",'
                 ' "naslov": "naslov kartice o glavnoj priči, najviše 75 znakova", "uvod": "jedna rečenica",'
                 ' "stavke": ["za svaku priču jedna rečenica, istim redom"], "short": "id Shorta glavne priče ili null",'
                 ' "hesteg": ["2-3 heštega"], "commons": "2-4 reči za Commons fotografiju glavne priče"}')
        izvor = "\n\n".join(f"Priča {i + 1}: {a.get('t')}\n{(a.get('l') or '')[:500]}" for i, a in enumerate(clanci))
        izvor = f"Glavna priča (ceo tekst): {glavni['_tekst'][:1500]}\n\n" + izvor
    return claude(f"Napiši YouTube objavu (Posts) kanala Prestonica.\n{PRAVILA}\nOblik odgovora (JSON): {oblik}\n\n"
                  f"{izvor}\n\nNaši Shortsovi iz poslednjih 36 h:\n{sh}", 2500)


# ---------------------------------------------------------------- fotografija

def apsolutna(u: str) -> str:
    return u if u.startswith("http") else SAJT + u.lstrip("/")


def kandidati_foto(glavni: dict, opis: dict) -> list[dict]:
    out = []
    sl = glavni.get("_slika") or glavni.get("i") or ""
    if sl and "unsplash" not in sl:               # Unsplash je ilustracija, često sa drugog mesta: ne za vest
        kr = glavni.get("_foto") or ""
        if not kr:
            kr = ("Foto: Wikimedia Commons" if "wikimedia" in sl else "Foto: X" if "twimg" in sl
                  else "Foto: YouTube" if "ytimg" in sl else "Foto: Prestonica")
        out.append({"url": apsolutna(sl), "kredit": kr})
    if opis.get("commons"):
        for c in DN.commons(str(opis["commons"]), n=3):
            if c.get("url"):
                out.append({"url": c["url"], "kredit": "Foto: " + c["potpis"]})
    if opis.get("short"):
        out.append({"url": f"https://i.ytimg.com/vi/{opis['short']}/maxresdefault.jpg", "kredit": "Kadar: Prestonica"})
    return out[:6]


def oceni_foto(prica: str, kand: list[dict]) -> dict | None:
    if not kand:
        return None
    sadrzaj = [{"type": "text", "text": f"Priča:\n{prica[:1200]}\n\nKandidati za fotografiju objave:"}]
    for i, k in enumerate(kand):
        sadrzaj += [{"type": "text", "text": f"Fotografija {i}"}, {"type": "image", "source": {"type": "url", "url": k["url"]}}]
    sadrzaj.append({"type": "text", "text": (
        "Oceni svaku fotografiju 0-10: koliko prikazuje baš osobu, mesto, instituciju ili događaj iz priče. 9-10 ista osoba ili "
        "isti događaj; 7-8 tačno mesto ili institucija; ispod 6 sve što samo liči (drugi grad, druga zemlja, generička fabrika). "
        "0 za logo TV kuće, veliki tekst preko slike, crtež, AI sliku, snimak ekrana dokumenta. Fotografija našeg Shorta sa "
        "natpisom dobija najviše 6. Vrati {\"ocene\": [{\"foto\": broj, \"ocena\": broj, \"fokus\": [x, y]}]}, fokus = "
        "tačka 0-1 koja mora ostati u kadru (lice ili glavni objekat).")})
    odg = claude(sadrzaj, 1500)
    try:
        oc = sorted(((float(o["ocena"]), int(o["foto"]), o.get("fokus")) for o in (odg or {}).get("ocene", [])
                     if str(o.get("foto", "")).isdigit() and int(o["foto"]) < len(kand)), reverse=True)
    except Exception:
        return None
    if oc and oc[0][0] >= 6:
        k = dict(kand[oc[0][1]])
        f = oc[0][2]
        if isinstance(f, list) and len(f) == 2:
            k["fokus"] = [float(f[0]), float(f[1])]
        return k
    return None


def preuzmi(url: str, cilj: Path) -> bool:
    try:
        r = requests.get(url, headers=UA, timeout=30)
        if r.status_code == 200 and len(r.content) > 20000:
            cilj.write_bytes(r.content)
            return True
    except Exception as ex:
        log.info("Fotografija %s: %s", url[:80], ex)
    return False


# ---------------------------------------------------------------- priprema objave

def pripremi(vrsta: str) -> dict | None:
    s = stanje()
    vec = set(s.get("objavljeno", []))
    sati = 12 if vrsta == "jutro" else 14 if vrsta == "vece" else 6
    kand = vesti(sati, vec)
    if len(kand) < 4:
        kand = vesti(24, vec)
    if not kand:
        log.info("Objave: nema novih vesti")
        return None
    shortsovi = nasi_shortsovi()
    izbor = izaberi_temu(kand, shortsovi, vrsta, s.get("teme", []))
    if not izbor:
        return None
    clanci = izbor["clanci"] if vrsta != "tema" else izbor["clanci"][:1]
    opis = napisi(vrsta, clanci, shortsovi)
    if not opis or not opis.get("naslov"):
        return None
    if opis.get("short") and not any(x["id"] == opis["short"] for x in shortsovi):
        opis["short"] = None
    glavni = clanci[0]
    foto = oceni_foto(f"{glavni.get('t')}\n{glavni.get('_tekst', '')}", kandidati_foto(glavni, opis))
    if not foto:
        log.info("Objave: nijedna fotografija ne odgovara priči '%s', preskačem (VIZUAL OBAVEZAN)", glavni.get("t"))
        s.setdefault("objavljeno", []).append(glavni["u"])   # ne nudi je ponovo
        sacuvaj(s)
        return None
    sada = datetime.now(BG)
    oznaka = f"{sada:%Y-%m-%d-%H%M}-{vrsta}"
    DIR.mkdir(parents=True, exist_ok=True)
    fot = DIR / f"{oznaka}-foto.jpg"
    if not preuzmi(foto["url"], fot):
        return None
    MESECI = ["januar", "februar", "mart", "april", "maj", "jun", "jul", "avgust", "septembar", "oktobar", "novembar", "decembar"]
    spec = {"kicker": opis.get("kicker") or "", "naslov": opis["naslov"], "foto": str(fot), "fokus": foto.get("fokus"),
            "kredit": foto["kredit"][:95], "datum": f"{sada.day}. {MESECI[sada.month - 1]} {sada.year}.",
            "brojevi": [b for b in (opis.get("brojevi") or []) if isinstance(b, list) and len(b) == 2][:3] if vrsta == "tema" else []}
    slika = kartica.napravi(spec, str(DIR / f"{oznaka}.jpg"))
    tekst = sastavi_tekst(vrsta, opis, clanci)
    return {"oznaka": oznaka, "vrsta": vrsta, "slika": slika, "tekst": tekst, "clanci": [a["u"] for a in clanci],
            "naslov": opis["naslov"], "short": opis.get("short")}


def sastavi_tekst(vrsta: str, opis: dict, clanci: list[dict]) -> str:
    hest = " ".join("#" + re.sub(r"[^\wČĆŽŠĐčćžšđ]", "", str(h)) for h in (opis.get("hesteg") or [])[:3] if str(h).strip())
    if vrsta == "tema":
        delovi = [opis.get("tekst", "").strip(), "", f"Ceo tekst: {apsolutna(clanci[0]['u'])}"]
        if opis.get("short"):
            delovi.append(f"Video: https://youtube.com/shorts/{opis['short']}")
    else:
        delovi = [opis.get("uvod", "").strip(), ""]
        stavke = opis.get("stavke") or []
        for i, a in enumerate(clanci):
            st = stavke[i] if i < len(stavke) and stavke[i] else a.get("t")
            delovi += [f"{i + 1}. {st}", apsolutna(a["u"]), ""]
        if opis.get("short"):
            delovi.append(f"Video: https://youtube.com/shorts/{opis['short']}")
        delovi.append("Sve vesti: https://prestonica.rs")
    if hest:
        delovi += ["", hest]
    return "\n".join(delovi).strip()


# ---------------------------------------------------------------- objavljivanje (Chromium)

def _proxy() -> dict | None:
    # poseban proxy samo za objave (OBJAVE_PROXY), da nalog kanala ne deli adresu sa yt-dlp-om; inače YT_PROXY
    p = os.environ.get("OBJAVE_PROXY", "").strip()
    if p and "://" not in p and p.count(":") == 3:
        _h, _p, _u, _l = p.split(":")
        p = f"http://{_u}:{_l}@{_h}:{_p}"
    p = p or DN.PROXY
    m = re.match(r"^(\w+)://(?:([^:@/]+):([^@/]+)@)?([^:/]+):(\d+)", p or "")
    if not m:
        return None
    pr = {"server": f"{m.group(1)}://{m.group(4)}:{m.group(5)}"}
    if m.group(2):
        pr.update(username=m.group(2), password=m.group(3))
    return pr


def _uvezi_kolacice(ctx) -> int:
    """cookies.txt (Netscape oblik) -> u trajni profil. Posle uvoza fajl se briše: dalje živi samo profil."""
    if not KOLACICI.exists():
        return 0
    kol = []
    for red in KOLACICI.read_text(errors="ignore").splitlines():
        if red.startswith("#HttpOnly_"):
            red = red[len("#HttpOnly_"):]
        elif not red.strip() or red.startswith("#"):
            continue
        p = red.split("\t")
        if len(p) < 7:
            continue
        dom, _, put, sig, ist, ime, vr = p[:7]
        if not any(d in dom for d in ("google", "youtube")):
            continue
        c = {"name": ime, "value": vr, "domain": dom, "path": put or "/", "secure": sig.upper() == "TRUE",
             "httpOnly": False, "sameSite": "None" if sig.upper() == "TRUE" else "Lax"}
        if ist.isdigit() and int(ist) > 0:
            c["expires"] = int(ist)
        if ime.startswith("__Host-"):
            c.pop("domain")
            c["url"] = "https://" + dom.lstrip(".") + "/"
            c.pop("path")
        kol.append(c)
    ctx.add_cookies(kol)
    KOLACICI.unlink()
    s = stanje()
    s["prijava"] = None                 # nova prijava: robot sme ponovo da pokuša
    s.pop("provera", None)
    sacuvaj(s)
    log.info("Objave: uvezeno %d kolačića naloga u profil", len(kol))
    return len(kol)


class Pregledac:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        PROFIL.mkdir(parents=True, exist_ok=True)
        self.ctx = self.pw.chromium.launch_persistent_context(
            str(PROFIL), executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"), headless=True,
            proxy=_proxy(), locale="en-US", timezone_id="Europe/Belgrade", viewport={"width": 1280, "height": 1000},
            args=["--no-sandbox", "--disable-dev-shm-usage", "--lang=en-US",
                  "--disable-http2"])   # kroz ISP proxy Chromium visi na HTTP/2 za google/youtube (provereno 17.12.)
        _uvezi_kolacice(self.ctx)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def zatvori(self):
        try:
            self.ctx.close()
            self.pw.stop()
        except Exception:
            pass

    def snimak(self, ime: str):
        try:
            self.page.screenshot(path=str(DIR / f"{datetime.now(BG):%Y%m%d-%H%M%S}-{ime}.png"))
        except Exception:
            pass

    def otvori_objave(self) -> bool:
        p = self.page
        p.goto(f"https://www.youtube.com/channel/{KANAL}/posts?hl=en&persist_hl=1", wait_until="domcontentloaded", timeout=90000)
        p.wait_for_timeout(6000)
        for dugme in ("Accept all", "Reject all"):                       # pristanak na kolačiće (EU), ako se pojavi
            b = p.get_by_role("button", name=dugme)
            if b.count():
                b.first.click()
                p.wait_for_timeout(3000)
                break
        self.proveri_zastitu()
        polje = p.locator("#contenteditable-root, ytd-backstage-post-dialog-renderer [contenteditable=true]")
        return polje.count() > 0

    def proveri_zastitu(self):
        """Ako Google/YouTube traži proveru (prijava, captcha, „neobična aktivnost”), staje odmah: bez ponavljanja."""
        p = self.page
        try:
            tekst = p.inner_text("body", timeout=5000)[:20000]
        except Exception:
            tekst = ""
        if "accounts.google.com" in p.url or PROVERA.search(tekst):
            self.snimak("provera")
            raise RuntimeError("PRIJAVA: Google traži proveru naloga (" + (PROVERA.search(tekst).group(0) if PROVERA.search(tekst) else p.url[:60]) + ")")

    def kucaj(self, tekst: str):
        """Kuca kao čovek: znak po znak, sa malim nasumičnim pauzama, Enter između redova."""
        p = self.page
        for i, red in enumerate(tekst.split("\n")):
            if i:
                p.keyboard.press("Enter")
                p.wait_for_timeout(random.randint(150, 500))
            for rec in re.findall(r"\S+\s*|\s+", red):
                if rec.startswith("http"):
                    p.keyboard.insert_text(rec)         # linkove odjednom, kao nalepljene
                else:
                    p.keyboard.type(rec, delay=random.randint(18, 45))
                if random.random() < 0.08:
                    p.wait_for_timeout(random.randint(300, 1200))

    def prijavljen(self) -> bool:
        ok = self.otvori_objave()
        if not ok:
            self.snimak("prijava")
        return ok

    def objavi(self, slika: str, tekst: str) -> bool:
        p = self.page
        if not self.otvori_objave():
            self.snimak("nema-polja")
            raise RuntimeError("PRIJAVA: polje za objavu ne postoji (nalog nije prijavljen ili nema pravo na kanal)")
        polje = p.locator("#contenteditable-root, ytd-backstage-post-dialog-renderer [contenteditable=true]").first
        polje.click()
        p.wait_for_timeout(800)
        with p.expect_file_chooser(timeout=20000) as fc:
            p.locator('button[aria-label="Add an image"]').first.click()      # dugme „Image” (aria-label proveren 16.12.)
        fc.value.set_files(slika)
        p.wait_for_timeout(6000)
        polje.click()
        self.kucaj(tekst)
        p.wait_for_timeout(random.randint(2000, 5000))
        upisano = polje.inner_text()
        if tekst.split("\n")[0][:40] not in upisano:
            self.snimak("tekst")
            raise RuntimeError("tekst nije upisan u polje")
        dugme = p.locator("ytd-backstage-post-dialog-renderer #submit-button button, #submit-button button").first
        if not dugme.count():
            dugme = p.get_by_role("button", name=re.compile(r"^Post$")).first
        self.proveri_zastitu()
        dugme.click()
        for _ in range(30):
            p.wait_for_timeout(2000)
            if p.get_by_text(re.compile(r"Post published|Your post (is|has been) (live|published)", re.I)).count():
                return True
            # posle objave polje se isprazni, a objava se pojavi na vrhu liste
            try:
                if not polje.inner_text().strip() and p.get_by_text(tekst.split("\n")[0][:50]).count():
                    return True
            except Exception:
                pass
        self.snimak("posle-objave")
        return False


def objavi_sada(vrsta: str, samo_proba: bool = False) -> dict | None:
    pr = pripremi(vrsta)
    if not pr:
        return None
    log.info("Objave: pripremljeno %s: %s", pr["oznaka"], pr["naslov"])
    (DIR / f"{pr['oznaka']}.txt").write_text(pr["tekst"])
    if samo_proba:
        return pr
    br = Pregledac()
    try:
        ok = br.objavi(pr["slika"], pr["tekst"])
    finally:
        br.zatvori()
    s = stanje()
    s["prijava"] = True
    if ok:
        s.setdefault("objavljeno", []).extend(pr["clanci"])
        s.setdefault("teme", []).append(pr["naslov"])
        s["teme"] = s["teme"][-40:]
        s.setdefault("istorija", []).append({k: pr[k] for k in ("oznaka", "vrsta", "naslov", "short")} | {"clanci": pr["clanci"]})
        s["istorija"] = s["istorija"][-200:]
        log.info("Objave: OBJAVLJENO %s", pr["oznaka"])
    sacuvaj(s)
    return pr if ok else None


# ---------------------------------------------------------------- petlja

def petlja():
    log.info("Objave: termini %s (Beograd), kanal %s", ", ".join(SATI), KANAL)
    while True:
        s, pauza = {}, 60
        try:
            sada = datetime.now(BG)
            s = stanje()
            dan = f"{sada:%Y-%m-%d}"
            if s.get("prijava") is False and not KOLACICI.exists():
                time.sleep(600)                  # čeka novu prijavu; ne pokušava ništa (zaštita naloga)
                continue
            danas = [k for k, v in s.get("termini", {}).items() if k.startswith(dan) and v == "objavljeno"]
            poslednja = s.get("poslednja_objava")
            for hhmm in SATI:
                h, m = map(int, hhmm.split(":"))
                pomak = int(hashlib.sha256(f"{dan}{hhmm}".encode()).hexdigest(), 16) % (POMAK_MIN + 1)
                t = sada.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(minutes=pomak)
                kljuc = f"{dan} {hhmm}"
                if sada < t or kljuc in s.get("termini", {}):
                    continue
                if len(danas) >= MAKS_DNEVNO:
                    s.setdefault("termini", {})[kljuc] = "preskočeno: dnevni maksimum"
                    sacuvaj(s)
                    continue
                if poslednja and sada - datetime.fromisoformat(poslednja) < timedelta(minutes=RAZMAK_MIN):
                    continue                     # sačekaj razmak, termin ostaje otvoren do KASNI_MIN
                if (sada - t) > timedelta(minutes=KASNI_MIN):
                    s.setdefault("termini", {})[kljuc] = "propušteno"
                    sacuvaj(s)
                    continue
                vrsta = vrsta_termina(hhmm)
                pokusaji = s.setdefault("pokusaji", {}).get(kljuc, 0)
                s["pokusaji"][kljuc] = pokusaji + 1
                sacuvaj(s)
                try:
                    pr = objavi_sada(vrsta)
                    ishod = "objavljeno" if pr else "nije objavljeno"
                except Exception as ex:
                    ishod = f"greška: {ex}"[:200]
                    log.warning("Objave %s: %s\n%s", kljuc, ex, traceback.format_exc()[-1500:])
                    if "PRIJAVA" in str(ex):
                        s2 = stanje()
                        s2["prijava"] = False
                        sacuvaj(s2)
                s = stanje()
                if ishod == "objavljeno":
                    s["poslednja_objava"] = datetime.now(BG).isoformat()
                if ishod == "objavljeno" or s["pokusaji"].get(kljuc, 0) >= POKUSAJA or "PRIJAVA" in ishod:
                    s.setdefault("termini", {})[kljuc] = ishod
                    s["termini"] = dict(list(s["termini"].items())[-100:])
                    sacuvaj(s)
                log.info("Objave %s (%s): %s", kljuc, vrsta, ishod)
                if ishod != "objavljeno":
                    pauza = 900                  # sledeći pokušaj istog termina za 15 minuta
                break                            # jedan termin po krugu
        except Exception as ex:
            log.warning("Objave petlja: %s", ex)
        time.sleep(pauza if s.get("prijava") is not False else 600)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    a = sys.argv[1:] or ["petlja"]
    if a[0] == "proba":
        pr = objavi_sada(a[1] if len(a) > 1 else "tema", samo_proba=True)
        print(json.dumps(pr, ensure_ascii=False, indent=1) if pr else "nema objave")
    elif a[0] == "sada":
        print("objavljeno" if objavi_sada(a[1] if len(a) > 1 else "tema") else "NIJE objavljeno")
    elif a[0] == "prijava":
        br = Pregledac()
        try:
            ok = br.prijavljen()
        finally:
            br.zatvori()
        s = stanje()
        s["prijava"] = ok
        sacuvaj(s)
        print("PRIJAVLJEN" if ok else "NIJE PRIJAVLJEN")
    elif UKLJUCENO:
        petlja()
    else:
        log.info("Objave isključene (OBJAVE=0)")
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
