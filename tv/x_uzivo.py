"""X prenosi bez klika: zvanični X Livestream API (docs.x.com/livestream-api) umesto dugmeta "Go Live".

Režija i paralelni prenosi samo kažu šta treba da ide na kom X izvoru (postavi / skloni), a posebna nit
pokreće prenos sa tačnim nazivom, menja naziv, proverava da li još ide i završava ga posle kraja. Tako spor
ili nedostupan X nikad ne zadržava program.

Način rada, X_NACIN:
  sednice (podrazumevano): svaka sednica dobija svoj X prenos, sa svojim nazivom i objavom;
  stalno: ceo TV program je jedan trajan X prenos (izvor 1), naziv prati program; odbori 2 i 3 imaju svoje;
  rucno: ništa se ne pokreće samo, u Live Studiju se pritiska "Go Live".

Ključevi (isti kao za X objave portala): X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET. Bez njih važi
"rucno". Ako X odbije pokretanje, na telefon stiže obaveštenje sa gotovim nazivom za ručno pokretanje.
Za vreme izborne tišine ništa se ne pokreće samo, a ono što ide se završava.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import quote

import requests

import tisina as IT

log = logging.getLogger("rezija")

API = "https://api.x.com/2"
PODACI = Path(os.environ.get("PODACI", "/data"))
STANJE = PODACI / "x-uzivo.json"
KLJUCEVI = tuple((os.environ.get(k) or "").strip()
                 for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"))
NACIN = (os.environ.get("X_NACIN") or "sednice").strip().lower()
if NACIN not in ("sednice", "stalno") or not all(KLJUCEVI):
    NACIN = "rucno"
IZVORI = {"1": "Prestonica TV server", "2": "Prestonica prenos 2", "3": "Prestonica prenos 3"}
STALNI_NAZIV = "UŽIVO: Prestonica TV | Skupština, vesti i izjave 24/7"
PERIOD = 10             # s između krugova niti
SIGNAL = 20             # s da signal stigne do X-a pre pokretanja
PROVERA = 300           # s između provera da li prenos još ide
PONOVO = 120            # s pauze posle greške
NAJVISE_POKRETANJA = 4  # po sednici, da kvar ne napravi niz objava
OBNOVA = 20 * 3600      # stalni prenos se obnavlja pre granice od 24 h


CIR = {**dict(zip("абвгдђежзијклмнопрстћуфхцчш", "abvgdđežzijklmnoprstćufhcčš")), "љ": "lj", "њ": "nj", "џ": "dž"}
CIR = str.maketrans({**CIR, **{k.upper(): v.capitalize() for k, v in CIR.items()}})
# "Treća sednica Odbora za finansije u sredu ..." -> "Odbor za finansije"
SEDNICA = re.compile(r"^(?:[\w.]+\s+){0,3}sednica\s+odbora\s+(?=za\b|o\b)", re.I)
TERMIN = re.compile(r"[\s,]+(?:(?:u|na)\s+(?:ponedeljak|utorak|sredu|četvrtak|petak|subotu|nedelju)\b.*"
                    r"|\d{1,2}\.\s*(?:\d{1,2}\.|januar|februar|mart|april|maj|jun|jul|avgust|septemb|oktob|novemb|decemb).*"
                    r"|(?:u|od|sa početkom u)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:h|čas|sat).*)$", re.I)


def naziv(src: dict) -> str:
    """Tačan naziv prenosa, npr. "UŽIVO: Odbor za finansije | Skupština Srbije" (najviše 100 znakova)."""
    n = " ".join(str(src.get("naslov") or src.get("kratko") or "Prenos").translate(CIR).split())
    n = (TERMIN.sub("", SEDNICA.sub("Odbor ", n)) or n).rstrip(" .,")
    n = n[:1].upper() + n[1:]
    kuca = str(src.get("kratko") or "").translate(CIR).strip()
    kuca = "Skupština Srbije" if kuca in ("", "Narodna skupština") else kuca
    rep = "" if kuca.lower() == n.lower() else f" | {kuca}"
    mesta = 100 - len("UŽIVO: ") - len(rep)
    if len(n) > mesta:
        n = n[:mesta - 1].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"
    return f"UŽIVO: {n}{rep}"


def potpis(metod: str, url: str, kljucevi=KLJUCEVI, nonce: str | None = None, t: int | None = None) -> str:
    """OAuth 1.0a zaglavlje (HMAC-SHA1); telo je JSON pa ne ulazi u potpis. Adresa je bez upita (?...)."""
    k, s, tk, ts = kljucevi
    e = lambda v: quote(str(v), safe="~")
    p = {"oauth_consumer_key": k, "oauth_nonce": nonce or secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
         "oauth_timestamp": str(t or int(time.time())), "oauth_token": tk, "oauth_version": "1.0"}
    osnova = "&".join((metod, e(url), e("&".join(f"{e(a)}={e(b)}" for a, b in sorted(p.items())))))
    p["oauth_signature"] = base64.b64encode(hmac.new(f"{e(s)}&{e(ts)}".encode(), osnova.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{e(a)}="{e(b)}"' for a, b in sorted(p.items()))


class XGreska(Exception):
    def __init__(self, status: int, opis: str):
        super().__init__(f"{status} {opis}")
        self.status = status


def api(metod: str, put: str, telo: dict | None = None):
    url = f"{API}/{put}"
    r = requests.request(metod, url, json=telo, headers={"Authorization": potpis(metod, url)}, timeout=20)
    try:
        j = r.json()
    except Exception:
        j = {}
    if not r.ok:
        raise XGreska(r.status_code, str(j.get("detail") or j.get("title") or "")[:200])
    return j.get("data")


class XUzivo:
    def __init__(self, obavesti=None):
        self.obavesti = obavesti or (lambda naslov, tekst: None)
        self.brava = threading.Lock()
        self.zeljeno: dict[str, dict | None] = {}   # mesto -> {"id", "naziv", "od"}; None = treba da stane
        self.izvori: dict[str, str] = {}
        self.cekaj: dict[str, float] = {}
        try:
            self.d = json.loads(STANJE.read_text())     # mesto -> prenos koji ide (preživi ponovno pokretanje)
        except Exception:
            self.d = {}
        self.brojac: dict[tuple, int] = {}              # (mesto, id) -> broj pokretanja
        self.gotovo: set[tuple] = set()                 # ručno završeno ili odbijeno: ne pokreći ponovo
        self.javljeno: set[tuple] = set()

    # ---- poziva režija (nikad ne čeka mrežu)
    def postavi(self, mesto, id_: str, naslov: str):
        m = str(mesto)
        with self.brava:
            z = self.zeljeno.get(m)
            od = z["od"] if z and z["id"] == id_ else time.time()
            self.zeljeno[m] = {"id": id_, "naziv": naslov, "od": od}

    def skloni(self, mesto):
        with self.brava:
            self.zeljeno[str(mesto)] = None

    def pokreni_nit(self):
        if NACIN != "rucno":
            threading.Thread(target=self._petlja, daemon=True, name="x-uzivo").start()
            log.info("X: prenosi se pokreću sami (način: %s)", NACIN)
        return self

    # ---- nit
    def _petlja(self):
        while True:
            self.krug()
            time.sleep(PERIOD)

    def krug(self):
        with self.brava:
            posao = dict(self.zeljeno)
        for m, z in posao.items():
            if time.time() < self.cekaj.get(m, 0):
                continue
            if IT.aktivna():
                z = None
            try:
                self._uskladi(m, z)
            except Exception as e:
                self.cekaj[m] = time.time() + PONOVO
                log.warning("X uživo, mesto %s: %s", m, e)
                if z and not self.d.get(m):
                    if isinstance(e, XGreska) and e.status in (400, 401, 403):
                        self.gotovo.add((m, z["id"]))   # ponavljanje ne pomaže
                    self._javi(m, z)

    def _javi(self, m: str, z: dict):
        k = (m, z["id"])
        if k not in self.javljeno:
            self.javljeno.add(k)
            self.obavesti("X prenos nije krenuo sam", f"Naziv: {z['naziv']}\nIzvor: {IZVORI.get(m, m)}. "
                          "Otvori Live Studio, New Livestream, Go Live.")

    def _sacuvaj(self):
        tmp = STANJE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False))
        tmp.replace(STANJE)

    def _izvor(self, m: str) -> str:
        if m not in self.izvori:
            po_imenu = {s.get("name"): s["id"] for s in api("GET", "sources") or []}
            self.izvori = {k: po_imenu[i] for k, i in IZVORI.items() if i in po_imenu}
        if m not in self.izvori:
            raise XGreska(404, f"nema X izvora „{IZVORI.get(m, m)}”")
        return self.izvori[m]

    def _zavrsi(self, m: str):
        x = self.d[m]
        try:
            api("PUT", f"broadcasts/{x['bid']}/state", {"state": "END"})
        except XGreska as e:
            if e.status not in (400, 403, 404):         # već završen ili obrisan: samo zaboravi
                raise
        del self.d[m]
        self._sacuvaj()
        log.info("X: završen prenos %s „%s”", x["bid"], x["naziv"])

    def _uskladi(self, m: str, z: dict | None):
        x, sad = self.d.get(m), time.time()
        if x and (not z or z["id"] != x["id"]):
            self._zavrsi(m)
            x = None
        if not z:
            return
        k = (m, z["id"])
        if x and x["id"] == "stalno" and sad - x["od"] > OBNOVA:
            self._zavrsi(m)
            self.brojac.pop(k, None)
            x = None
        if x and sad - x.get("provera", 0) > PROVERA:
            try:
                stanje = (api("GET", f"broadcasts/{x['bid']}") or {}).get("state")
            except XGreska as e:
                if e.status != 404:
                    raise
                stanje = "ENDED"
            x["provera"] = sad
            if stanje not in ("RUNNING", "PRE_PUBLISHED"):
                log.info("X: prenos %s više ne ide (%s)", x["bid"], stanje)
                if stanje in ("ENDED", "CANCELED"):     # završen rukom na X-u: poštuj
                    self.gotovo.add(k)
                del self.d[m]
                self._sacuvaj()
                x = None
        if x:
            if x["naziv"] != z["naziv"]:
                api("PUT", f"broadcasts/{x['bid']}", {"title": z["naziv"]})
                x["naziv"] = z["naziv"]
                self._sacuvaj()
                log.info("X: nov naziv „%s”", z["naziv"])
            return
        if k in self.gotovo or sad - z["od"] < SIGNAL:
            return
        n = self.brojac.get(k, 0)
        if n >= NAJVISE_POKRETANJA:
            self.gotovo.add(k)
            self._javi(m, z)
            return
        # ponovno pokretanje iste sednice ne pravi novu objavu
        b = api("POST", "broadcasts", {"source_id": self._izvor(m), "title": z["naziv"], "locale": "sr",
                                       "chat_option": 2, "should_not_tweet": n > 0})
        self.brojac[k] = n + 1
        # ako je na izvoru već išao prenos (npr. pokrenut rukom), X vraća njega sa starim nazivom: naziv se menja u sledećem krugu
        self.d[m] = {"bid": b["id"], "id": z["id"], "naziv": b.get("title") or "", "od": sad, "provera": sad}
        self._sacuvaj()
        log.info("X: uživo „%s” %s", z["naziv"], b.get("share_url") or b["id"])
