"""Fotografije: tvoja arhiva -> Wikimedia Commons (prave fotografije osoba) -> Unsplash -> Pexels -> rezerva.
Domaće vesti (P9, 22.12.2026): bez Unsplash-a i Pexels-a, pravila su u config/slike.yaml i engine/domace.py.
Fotografije drugih medija: samo sa tog događaja, uz potpis i bez agencija (engine/medijske.py, 22.12.2026)."""
from __future__ import annotations

import logging
import re
import time
from urllib.parse import unquote

import requests

from .config import Config
from . import fokus as _fokus
from . import kvalitet as _kv
from .domace import PravilaSlika
from .medijske import Medijske
from .subjekat import glavna_osoba, ime_u_nazivu, slika_odgovara, strano_pismo, tema_u_naslovu, osetljiv_naziv
from .util import age_hours, fold

log = logging.getLogger("prestonica")
UA = "PrestonicaBot/1.0 (+https://prestonica.rs/o-nama.html)"
FREE_LICENSES = ("cc-by", "cc by", "cc0", "public domain", "pd", "cc-by-sa", "cc by-sa")


class Images:
    def __init__(self, cfg: Config, live: bool):
        self.cfg = cfg
        self.live = live
        self.lib = cfg.foto.get("fotografije", []) or []
        self.fallback = cfg.foto.get("rezerva", {}) or {}
        self.pravila = PravilaSlika(getattr(cfg, "slike", None))
        self.medijske = Medijske(getattr(cfg, "slike", None))   # run.py dodaje model koji gleda (medijske.oko)
        # portreti iz banke (polje "osoba"): samo uz vest o toj osobi, nikad po ključnim rečima
        self.portreti: dict[str, list[dict]] = {}
        for f in self.lib:
            for ime in [f["osoba"], *(f.get("osoba_i") or [])] if f.get("osoba") else []:   # osoba_i: drugi zapis imena
                self.portreti.setdefault(fold(ime), []).append(f)
        self.used: dict[str, int] = {}
        self.recent: list[dict] = []
        self.cache: dict = {}          # run.py ovde stavlja state["foto_cache"] (rezultati pretrage, 7 dana)
        self.known: dict[str, dict] = {}  # run.py: fold(ime) -> potvrđena fotografija ličnosti (Wikidata identitet ili redakcija)

    def note_used(self, articles: list[dict]) -> None:
        self.recent = list(articles)
        for a in articles:
            src = (a.get("image") or {}).get("src")
            if src:
                self._zabelezi(src)

    @staticmethod
    def _fajl(src: str) -> str:
        """Isti Commons fajl u drugoj veličini (500px, 1280px, original) je ista fotografija."""
        if "wikimedia.org/" not in src:
            return src
        return "wm:" + unquote(re.sub(r"^\d+px-", "", src.split("?")[0].rsplit("/", 1)[-1]))

    def _zabelezi(self, src: str) -> None:
        for k in {src, self._fajl(src)}:
            self.used[k] = self.used.get(k, 0) + 1

    def _puta(self, src: str) -> int:
        """Koliko je puta fotografija korišćena u poslednja 72 sata, u bilo kojoj veličini."""
        return self.used.get(self._fajl(src), 0)

    # --- 0. Isti nastavak priče ne dobija istu fotografiju ---
    def _siblings_used(self, a: dict) -> set[str]:
        tags = {fold(t) for t in a.get("tags", [])} | {fold(p) for p in a.get("people", [])}
        out = set()
        for b in self.recent:
            if b is a or b.get("id") == a.get("id"):
                continue
            bt = {fold(t) for t in b.get("tags", [])} | {fold(p) for p in b.get("people", [])}
            if len(tags & bt) >= 2 or (set(map(fold, a.get("people", []))) & set(map(fold, b.get("people", [])))):
                src = (b.get("image") or {}).get("src")
                if src:
                    out.add(src)
        return out

    # --- 1a. Commons pretraga: tačno poklapanje naziva u imenu fajla, najnovije i najkvalitetnije prvo ---
    _BAD = re.compile(r"signature|potpis|logo|symbol|simbol|coat of arms|\bgrb\b|\bmap\b|mapa|rendering|render|diagram|poster|plakat|stamp|marka|banknote|icon", re.I)

    def _commons_search(self, phrase: str, person: bool) -> list[dict]:
        key = ("o:" if person else "t:") + fold(phrase)
        hit = self.cache.get(key)
        if hit and time.time() - hit.get("t", 0) < 7 * 86400:
            return hit["items"]
        items: list[dict] = []
        try:
            q = (f'intitle:"{phrase}" filetype:bitmap') if person else (f'"{phrase}" filetype:bitmap')
            params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrsearch": q,
                      "gsrlimit": 30, "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1600}
            if person:
                params["gsrsort"] = "create_timestamp_desc"
            r = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers={"User-Agent": UA}, timeout=15)
            pages = (r.json().get("query") or {}).get("pages", {})
            want = fold(phrase)
            for pg in sorted(pages.values(), key=lambda x: x.get("index", 99)):
                title = pg.get("title", "")[5:]
                ii = (pg.get("imageinfo") or [{}])[0]
                if ii.get("mime") != "image/jpeg" or self._BAD.search(title):
                    continue
                if want not in fold(title):
                    continue
                # zagrada sa drugim zanimanjem (npr. "(pesnik)") znači drugu osobu istog imena
                if person and re.search(r"\((?!cropped|\d)[^)]*[a-zčćšđž]{4,}[^)]*\)", title, re.I):
                    continue
                w, h = ii.get("width", 0), ii.get("height", 0)
                if w < 900 or h < 500:
                    continue
                md = ii.get("extmetadata", {})
                lic = fold(md.get("LicenseShortName", {}).get("value", ""))
                if not any(fold(x) in lic for x in FREE_LICENSES + ("attribution",)):
                    continue
                date = re.sub(r"<[^>]+>", "", md.get("DateTimeOriginal", {}).get("value", "") or md.get("DateTime", {}).get("value", ""))
                ym = re.search(r"(19|20)\d\d", date)
                artist = re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", "")).strip()[:60]
                items.append({"src": ii.get("thumburl") or ii.get("url"), "w": w, "h": h, "god": int(ym.group(0)) if ym else 0,
                              "credit": f"Wikimedia Commons / {artist or 'autor'} / {md.get('LicenseShortName', {}).get('value', '')}",
                              "link": ii.get("descriptionurl", ""), "naslov": title})
        except Exception as e:
            log.info("Commons pretraga (%s): %s", phrase, e)
            return []
        self.cache[key] = {"t": time.time(), "items": items[:20]}
        return items[:20]

    def _pick(self, items: list[dict], avoid: set[str]) -> dict | None:
        now_y = time.gmtime().tm_year
        best, best_s = None, -1e9
        for it in items:
            if it["src"] in avoid or self.pravila.zabranjena(it):
                continue
            s = 0.0
            s += max(0, 6 - (now_y - it["god"])) if it["god"] else 0      # novije je bolje
            s += 2.0 if it["w"] >= it["h"] * 1.2 else 0                       # vodoravna ide uz naslov
            s += 0.5 if it["w"] >= 1600 else 0
            s -= 3.0 * self.used.get(it["src"], 0)                            # ne ponavljaj
            if s > best_s:
                best, best_s = it, s
        if not best:
            return None
        return {"src": best["src"], "credit": best["credit"], "ilustracija": False, "local": False, "link": best["link"]}

    def set_xposts(self, posts: list[dict]) -> None:
        """Objave sa X-a iz ovog ciklusa, kao izvor fotografija."""
        self.xposts = posts or []

    @staticmethod
    def _iz_videa(src: str) -> bool:
        """Sličica video snimka sa X-a (amplify_video_thumb, ext_tw_video_thumb, tweet_video_thumb), a ne fotografija."""
        return "video_thumb" in src

    @staticmethod
    def _kao_naziv(ime: str, a: dict) -> bool:
        """Naziv naloga od jedne reči stoji u naslovu kao ime, a ne kao obična reč: kartica portala Mašina
        otišla je 25.12.2026. na vest o kralju Čarlsu zbog reči "mašina" u naslovu (P14)."""
        if len(fold(ime).split()) > 1:
            return True
        return any(w[0].isupper() and fold(w) == fold(ime) for w in re.findall(r"\w+", a.get("headline", "")))

    def _x_photo(self, a: dict, avoid: set[str]) -> dict | None:
        """Fotografija iz objave samog aktera na X-u.

        Uzima se samo sa naloga osobe ili institucije koja se u tekstu pominje, pa
        slika ne može da pripada drugom čoveku istog prezimena. Uz sliku uvek ide
        potpis čiji je nalog.

        Nalog osobe nije dokaz ko je na slici: 11 od 41 sličice videa u decembru nije prikazivalo osobu čije je
        ime nosilo (P12, Daniel 23.12.2026), a ni obična fotografija nije pouzdana, npr. snimak ekrana portala uz
        vest o Mariniki Tepić (P14, Daniel 25.12.2026). Uz naslov sa osobom zato nijedna slika sa X-a ne ide sama
        na vest, nego čeka urednika u polju slika_predlog. Urednik je pogleda i, ako je na njoj ta osoba, prepiše
        je u image i doda "osoba". Fotografija ima prednost nad sličicom videa."""
        if not getattr(self, "xposts", None):
            return None
        # Daniel 19.12.2026: slika sa X-a samo sa naloga GLAVNE osobe naslova, ili institucije/stranke
        # čije ime stoji u naslovu, i samo od danas (živa slika događaja, ne stara objava)
        glavna = glavna_osoba(a)
        naslov = " " + fold(a.get("headline", "")) + " "
        ljudi = {fold(str(p)) for p in (a.get("people") or [])}
        kandidati = []
        for p in self.xposts:
            if not p.get("slike") or age_hours(p.get("published", "")) > self.X_SATI:
                continue
            ime = str(p.get("ime") or "").strip()
            if not ime:
                continue
            if glavna and slika_odgovara(ime, a):
                kandidati.append(p)
            elif fold(ime) not in ljudi and len(fold(ime)) >= 3 and f" {fold(ime)} " in naslov and not glavna \
                    and self._kao_naziv(ime, a):
                kandidati.append(p)   # nalog institucije ili stranke iz naslova, vest bez glavne osobe
        kandidati.sort(key=lambda p: p.get("published", ""), reverse=True)
        predlozi = []
        for p in kandidati:
            for src in p["slike"]:
                if src in avoid:
                    continue
                img = {"src": src, "credit": f"Foto: @{p.get('x', '')} / X", "ilustracija": False,
                       "local": False, "link": f"https://x.com/{p.get('x', '')}/status/{p.get('id', '')}",
                       "osoba": "", "izvor_x": True,
                       "objavljeno": p.get("published", "")}
                if not glavna:
                    return img
                if not self.pravila.zabranjena(img):
                    predlozi.append(img)
        if predlozi and "slika_predlog" not in a:
            a["slika_predlog"] = min(predlozi, key=lambda i: self._iz_videa(i["src"]))
        return None

    def _person_photo(self, name: str, avoid: set[str]) -> dict | None:
        """Samo potvrđen identitet: fotografija iz profila ličnosti (Wikidata zapis ili unos redakcije).
        Nikad slobodna pretraga po imenu: isto prezime, druga osoba (Darko Šarić -> košarkaš Dario Šarić)."""
        if not name:
            return None
        slike = []
        ph = self.known.get(fold(name))
        if ph and ph.get("src"):
            slike.append({"src": ph["src"], "credit": ph.get("credit", ""), "ilustracija": False, "local": False,
                          "link": ph.get("link", ""), "osoba": name})
        for f in self.portreti.get(fold(name), []):
            slike.append({**self._iz_banke(f), "ilustracija": False, "osoba": name})
        zauzete = {self._fajl(x) for x in avoid}
        slike = [s for s in slike if self._fajl(s["src"]) not in zauzete and not self.pravila.zabranjena(s)]
        # P13 (Daniel 28.12.2026): ista fotografija se ne ponavlja dok ima druge iste osobe
        return min(slike, key=lambda s: self._puta(s["src"]), default=None)

    @staticmethod
    def _iz_banke(f: dict) -> dict:
        """Zapis banke kao slika vesti. Link vodi na stranicu fajla sa autorom i licencom."""
        img = {"src": "foto/" + f["fajl"], "credit": f.get("autor", "Arhiva"), "ilustracija": f.get("ilustracija", True), "local": True}
        if f.get("izvor"):
            img["link"] = f["izvor"]
        return img

    def wrong_person(self, a: dict) -> bool:
        """Postojeća fotografija sa Commons-a čiji naziv nosi prezime osobe iz teksta, a ta osoba nema potvrđenu
        fotografiju: verovatno druga osoba istog prezimena."""
        img = a.get("image") or {}
        if img.get("local") or img.get("ilustracija") or "wikimedia" not in (img.get("src", "") + img.get("link", "")):
            return False
        known_srcs = {v.get("src") for v in self.known.values()}
        if img.get("src") in known_srcs:
            return False
        from urllib.parse import unquote
        ref = fold(unquote(unquote(img.get("src", "") + " " + img.get("link", "")))).replace("_", " ")
        for p in a.get("people", []):
            parts = str(p).split()
            if len(parts) < 2 or fold(p) in self.known:
                continue
            first, sur = fold(parts[0]), fold(parts[-1])
            # prezime u nazivu fajla, a ime nije: druga osoba istog prezimena
            if len(sur) >= 4 and sur in ref and first not in ref:
                return True
        return False

    def _mediji(self) -> set[str]:
        """Imena medija koje portal prati.

        Ona se pojavljuju kao oznake u skoro svakom tekstu, a kao pojam pretrage
        slika su zamka: "Danas" na Wikimediji vraća fotografije poplava od tropske
        oluje Danas sa Filipina, a ne beogradski list."""
        if getattr(self, "_mediji_kes", None) is None:
            # samo cela imena: reč iz imena nije ime. "Srbije" je deo naziva RTS-a,
            # a "Vlada Srbije" je sasvim ispravna tema za fotografiju.
            self._mediji_kes = {fold(str((iz or {}).get("naziv") or "").strip())
                                for iz in (getattr(self.cfg, "izvori", None) or [])
                                if str((iz or {}).get("naziv") or "").strip()}
        return self._mediji_kes

    def _imena_u_tekstu(self, a: dict) -> set[str]:
        """Svi delovi imena osoba iz teksta. Oznaka koja je nečije prezime ne sme
        da ode u slobodnu pretragu: "Tramp" tako vrati sliku skitnica, "Mali" autobus."""
        delovi: set[str] = set()
        for p in (a.get("people") or []):
            for d in str(p).split():
                if len(d) >= 3:
                    delovi.add(fold(d))
            delovi.add(fold(str(p)))
        return delovi

    def pogresna_tema(self, a: dict) -> bool:
        """Postojeća fotografija sa Commons-a čiji naziv nosi ime medija iz teksta.

        Takva slika je skoro sigurno promašaj: "Danas" je vratio poplave od tropske
        oluje Danas, a ne list. Tekst se tada ponovo slika."""
        img = a.get("image") or {}
        if img.get("local") or img.get("ilustracija") or "wikimedia" not in (img.get("src", "") + img.get("link", "")):
            return False
        if img.get("src") in {v.get("src") for v in self.known.values()}:
            return False
        from urllib.parse import unquote

        ref = fold(unquote(unquote(img.get("src", "")))).replace("_", " ")
        mediji = self._mediji()
        for t in a.get("tags", []):
            f = fold(str(t).strip())
            if len(f) >= 4 and f in mediji and f in ref:
                return True
        return False

    def _topic_photo(self, a: dict, avoid: set[str]) -> dict | None:
        imena = self._imena_u_tekstu(a)
        mediji = self._mediji()
        for t in a.get("tags", [])[:5]:
            t = str(t).strip()
            # prezime osobe iz teksta nikad nije pojam za sliku
            if fold(t) in imena or any(fold(w) in imena for w in t.split()):
                continue
            # ime medija nije tema nego izvor
            if fold(t) in mediji:
                continue
            # jedna reč je previše dvosmislena preko jezika: isti niz slova znači
            # drugo na drugom jeziku i vraća sliku sa druge strane sveta
            if len(t.split()) < 2:
                continue
            # samo konkretni pojmovi: vlastita imena ili višečlani nazivi (npr. "hotel Jugoslavija", "Narodna skupština")
            if len(t) < 5 or not (any(w[:1].isupper() for w in t.split()) and (len(t.split()) >= 2 or t[:1].isupper())):
                continue
            # Zakon 1 (Daniel 19.12.2026): pojam mora da stoji u naslovu. "EXPO 2027" iz oznaka teksta o redu
            # vožnje Srbijavoza vratio je autobus iz Jokohame (Green×Expo 2027)
            if not tema_u_naslovu(t, a):
                continue
            img = self._pick(self._commons_search(t, person=False), avoid)
            if img and not strano_pismo(img) and not osetljiv_naziv(img, a):
                return img
        return None

    def pogresna_tema_pismo(self, a: dict) -> bool:
        """Postojeća Commons tematska slika čiji je naziv na stranom pismu (japanski, kineski, arapski...)."""
        img = a.get("image") or {}
        return not img.get("osoba") and not img.get("local") and (strano_pismo(img) or bool(osetljiv_naziv(img, a)))

    # --- 1. tvoja arhiva ---
    RASPON = 1.0      # koliko pogodak sme da bude slabiji od najboljeg da bi slika ušla u smenu

    def _library(self, text: str, naslov: str = "", kazna: bool = True, domaca: bool = False,
                 avoid: set[str] = frozenset(), bez: set[str] = frozenset()) -> tuple[dict | None, float]:
        """Fotografija iz arhive po ključnim rečima.

        Pogodak u naslovu vredi dvostruko: naslov kaže o čemu je tekst, dok se u
        telu uvek nađe poneka opšta reč. Bez toga tekst o zabrani emisije
        Informeru dobije fotografiju Skupštine, jer se reči poslanik i sednica
        pojave usput, a informer stoji u naslovu.

        P13 (Daniel, 28.12.2026): ista slika se ne ponavlja dok ima druge koja odgovara. Među slikama čiji je
        pogodak najviše RASPON slabiji od najboljeg bira se ona koja je najređe korišćena u poslednja 72 sata,
        a slika koju već nosi srodna vest (avoid) preskače se dok ima druge."""
        t = " " + fold(text) + " "
        h = " " + fold(naslov) + " "
        words, hwords = t.split(), h.split()
        pogoci: list[tuple[float, dict]] = []
        for f in self.lib:
            if f.get("osoba") or "foto/" + f["fajl"] in avoid:
                continue
            # strani stok iz banke ne ide uz domaću vest, a slika iz Srbije označena samo_domace ne ide uz stranu
            if (f["fajl"] in self.pravila.strane_u_banci) if domaca else f.get("samo_domace"):
                continue
            if self.pravila.zabranjena({"src": "foto/" + f["fajl"]}):
                continue
            s = 0.0
            for k in f.get("kljucne", []) + ([] if domaca else f.get("kljucne_strane", [])):
                k = fold(k)
                if k in bez:
                    continue
                if " " in k:
                    if f" {k}" in h:
                        s += 3.0
                    elif f" {k}" in t:
                        s += 1.5
                elif len(k) <= 3:
                    # Kratke ključne reči (eu, tv, k1, rem) traže tačan pogodak:
                    # kao prefiks hvataju svaku reč koja tako počinje, pa je tekst
                    # o Informeru zbog "eu" dobijao fotografiju Pariza.
                    if k in hwords:
                        s += 2.0
                    elif k in words:
                        s += 1.0
                elif any(w.startswith(k) for w in hwords):
                    s += 2.0
                elif any(w.startswith(k) for w in words):
                    s += 1.0
            # opšte reči ("beograd") vrede samo u naslovu: usputna "beogradska" u uvodu nije tema vesti
            if any(w.startswith(fold(k)) for k in f.get("kljucne_naslov", []) for w in hwords):
                s += 1.0
            if s <= 0:
                continue
            # Raznovrsnost: ista fotografija iz arhive gubi prednost, ali kazna je
            # ograničena. Bez granice je tekst o Informeru dobijao fotografiju Pariza,
            # jer je tačna fotografija već bila upotrebljena dva puta u istom prolazu.
            if kazna:
                s -= min(1.5, 0.7 * self.used.get("foto/" + f["fajl"], 0))
            if s > 0:
                pogoci.append((s, f))
        if not pogoci:
            return None, 0
        vrh = max(s for s, _ in pogoci)
        # jak pogodak (od 2 naviše) menja se samo drugim jakim pogotkom
        prag = max(vrh - self.RASPON, min(vrh, 2.0))
        s, f = min((x for x in pogoci if x[0] >= prag), key=lambda x: (self.used.get("foto/" + x[1]["fajl"], 0), -x[0]))
        return self._iz_banke(f), s

    def _rezerva_domaca(self, a: dict, avoid: set[str]) -> str:
        """Slika rubrike za domaću vest: najređe korišćena, i ako može ne ona koju već ima srodna vest."""
        r = self.pravila.rezerva
        spisak = (r.get("analiza") if a.get("kind") == "analiza" else None) or r.get(a.get("section", "")) or r.get("politika") or []
        u_banci = {x["fajl"] for x in self.lib}
        spisak = [f for f in spisak if f in u_banci and not self.pravila.zabranjena({"src": "foto/" + f})]
        if a.get("section") == "sport" and a.get("kind") != "analiza":
            spisak = [f for f in self.pravila.sport_rezerva(a, not self.pravila.strani_dogadjaj(a)) if f in u_banci] or spisak
        return min(spisak, key=lambda f: ("foto/" + f in avoid, self.used.get("foto/" + f, 0)), default="")

    def rezerva(self, a: dict, avoid: set[str] = frozenset()) -> dict:
        """Slika rubrike kad nijedan kandidat ne odgovara."""
        rubrika = "analiza" if a.get("kind") == "analiza" else a.get("section", "")
        if self.pravila.samo_nase(a):
            return self._fallback(rubrika, self._rezerva_domaca(a, avoid))
        u_banci = {x["fajl"] for x in self.lib}
        strane = [f for f in self.pravila.sport_rezerva(a, False) if f in u_banci] if rubrika == "sport" else []
        return self._fallback(rubrika, min(strane, key=lambda f: self.used.get("foto/" + f, 0), default=""))

    def _fallback(self, section: str, fajl: str = "") -> dict:
        f = fajl or self.fallback.get(section) or self.fallback.get("politika") or self.lib[0]["fajl"]
        meta = next((x for x in self.lib if x["fajl"] == f), {})
        return {**self._iz_banke({"fajl": f, **meta}), "ilustracija": True}

    # --- 2. Wikimedia Commons: prava fotografija osobe pod slobodnom licencom ---
    def _commons(self, person: str) -> dict | None:
        try:
            r = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                    "gsrsearch": f'"{person}" filetype:bitmap', "gsrlimit": 8,
                    "prop": "imageinfo", "iiprop": "url|extmetadata|mime", "iiurlwidth": 1400,
                },
                headers={"User-Agent": UA}, timeout=12,
            )
            pages = (r.json().get("query") or {}).get("pages", {})
            for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
                ii = (p.get("imageinfo") or [{}])[0]
                if ii.get("mime") not in ("image/jpeg", "image/png"):
                    continue
                md = ii.get("extmetadata", {})
                lic = fold(md.get("LicenseShortName", {}).get("value", ""))
                if not any(fold(x) in lic for x in FREE_LICENSES):
                    continue
                artist = re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", "")).strip()[:60]
                return {
                    "src": ii.get("thumburl") or ii.get("url"),
                    "credit": f"Wikimedia Commons / {artist or 'autor'} / {md.get('LicenseShortName', {}).get('value', '')}",
                    "ilustracija": False, "local": False, "link": ii.get("descriptionurl"),
                }
        except Exception as e:
            log.info("Commons nije uspeo: %s", e)
        return None

    # --- 3. Unsplash (besplatno; obavezan potpis autora i prijava preuzimanja) ---
    def _unsplash(self, query: str) -> dict | None:
        key = self.cfg.secrets.get("unsplash")
        if not key or not query:
            return None
        try:
            r = requests.get("https://api.unsplash.com/search/photos",
                             params={"query": query, "per_page": 10, "orientation": "landscape", "content_filter": "high"},
                             headers={"Authorization": f"Client-ID {key}", "Accept-Version": "v1"}, timeout=12)
            for ph in r.json().get("results", []):
                src = ph["urls"]["raw"] + "&w=1600&q=80&fm=jpg&fit=max"
                if self.used.get(src) or self.pravila.zabranjena({"src": src}):
                    continue
                try:  # Unsplash pravila: prijavi korišćenje fotografije
                    requests.get(ph["links"]["download_location"], headers={"Authorization": f"Client-ID {key}"}, timeout=8)
                except Exception:
                    pass
                user = ph.get("user", {})
                return {"src": src, "credit": f"Unsplash / {user.get('name', '')}", "ilustracija": True, "local": False,
                        "alt": ph.get("alt_description") or "", "link": (user.get("links") or {}).get("html", "")}
        except Exception as e:
            log.info("Unsplash nije uspeo: %s", e)
        return None

    # --- 4. Pexels (rezervno, ako imaš stari ključ) ---
    def _pexels(self, query: str) -> dict | None:
        key = self.cfg.secrets.get("pexels")
        if not key or not query:
            return None
        try:
            r = requests.get("https://api.pexels.com/v1/search", params={"query": query, "per_page": 10, "orientation": "landscape"},
                             headers={"Authorization": key}, timeout=12)
            for ph in r.json().get("photos", []):
                src = ph["src"]["large2x"]
                if self.used.get(src) or self.pravila.zabranjena({"src": src}):
                    continue
                return {"src": src, "credit": f"Pexels / {ph.get('photographer', '')}", "ilustracija": True, "local": False,
                        "alt": ph.get("alt", "")}
        except Exception as e:
            log.info("Pexels nije uspeo: %s", e)
        return None

    # Poverenje: koliko je dokazano da slika prikazuje ono o cemu tekst govori.
    # Merilo nije lepota nego identifikacija, zato stok nikada ne pobedjuje
    # potvrdjeno lice, ma koliko bolje izgledao.
    P_X = 9.5         # fotografija iz današnje objave samog aktera: živa slika događaja ima prednost (Zakon 3)
    X_SATI = 24       # "skoro uživo": samo objave od poslednja 24 sata
    P_MEDIJ = 9.2     # fotografija samog događaja sa portala, proverena i potpisana
    P_OSOBA = 9.0     # potvrdjen identitet: Wikidata zapis ili unos redakcije
    P_TEMA = 5.0      # Commons pretraga po pojmu iz teksta
    P_STOK = 3.0      # Unsplash ili Pexels: ilustracija, nikad dokaz
    PRAG_MREZA = 6.0  # iznad ovoga ne diramo mrezu
    PRAG_STOK = 4.0   # ispod ovoga vredi platiti stok pretragu

    def _sumnjiv_commons(self, img: dict, a: dict) -> bool:
        """Commons kandidat cije ime datoteke nosi prezime osobe iz teksta, ali ne i
        njeno ime: skoro uvek drugi covek istog prezimena. Tako je tekst o sudjenju
        Darku Saricu dobio fotografiju kosarkasa Darija Sarica."""
        if img.get("local") or "wikimedia" not in (img.get("src", "") + img.get("link", "")):
            return False
        from urllib.parse import unquote
        ref = fold(unquote(unquote(img.get("src", "") + " " + img.get("link", "")))).replace("_", " ")
        for p in a.get("people", []):
            delovi = str(p).split()
            if len(delovi) < 2 or fold(p) in self.known:
                continue
            ime, prezime = fold(delovi[0]), fold(delovi[-1])
            if len(prezime) >= 4 and prezime in ref and ime not in ref:
                return True
        return False

    def choose(self, a: dict, hint: dict) -> dict:
        """Skupi kandidate iz svih izvora, boduj ih po pouzdanosti, uzmi najboljeg.

        Ranije je ovo bio lanac u kome je pobedjivao prvi pogodak, pa je slaba
        fotografija sa Commons-a tukla jaku iz arhive samo zato sto je bila ranije
        u redu. Sada se porede.

        Mreza se ne dira dok se ne iscrpi ono sto je besplatno i trenutno: arhiva,
        objave aktera i potvrdjena lica citaju se iz memorije. Commons ide tek ako
        je najbolje do tada slabo, a stok tek ako je i posle Commons-a slabo. Bez
        toga bi Unsplash demo kvota od 50 zahteva na sat pukla u dva ciklusa."""
        text = " ".join([a["headline"], a["lead"], " ".join(a.get("tags", [])), " ".join(a.get("people", []))])
        avoid = self._siblings_used(a)
        bez = self.pravila.samo_pomenuto(a)       # mesto koje se samo pominje ne bira sliku
        samo_nase = self.pravila.samo_nase(a)     # P9: domaća vest, bez stranog stoka
        kandidati: list[tuple[float, int, dict]] = []

        def dodaj(img: dict | None, bod: float) -> None:
            if not img or not img.get("src") or img["src"] in avoid or self.pravila.zabranjena(img):
                return
            # Zakon 1 (Daniel 19.12.2026): lice na slici mora biti glavna osoba naslova, 100%
            if img.get("osoba") and not slika_odgovara(img["osoba"], a):
                log.info("Slika odbijena (%s nije glavna osoba naslova): %s", img["osoba"], a.get("headline", "")[:60])
                return
            if "wikimedia" in img.get("src", "") + img.get("link", ""):
                from urllib.parse import unquote
                tudja = ime_u_nazivu(unquote(unquote(img.get("src", "") + " " + img.get("link", ""))).replace("_", " "), a)
                if tudja:
                    log.info("Slika odbijena (u nazivu je %s): %s", tudja, a.get("headline", "")[:60])
                    return
            kandidati.append((bod, len(kandidati), img))

        def najbolji() -> float:
            return max(kandidati)[0] if kandidati else 0.0

        # 1. besplatno i trenutno
        # Ocenu daje jacina pogotka kljucnih reci, bez kazne za ponovljenu upotrebu:
        # inace cesto koriscena a tacna fotografija ispadne iz igre, pa tekst o
        # izborima dobije nasumicnu stok sliku stranog parlamenta. Kazna se posle
        # oduzima od ocene, da bira izmedju arhivskih, ali ne moze da izbaci arhivu.
        lib, lib_s = self._library(text, a.get("headline", ""), kazna=False, domaca=samo_nase, avoid=avoid, bez=bez)
        if lib and lib_s >= 2:
            kazna = min(1.0, 0.5 * self.used.get(lib["src"], 0))
            dodaj(lib, min(7.0, 2.0 + 0.6 * lib_s) - kazna)
        if self.live:
            dodaj(self._x_photo(a, avoid), self.P_X)
            if najbolji() < self.P_MEDIJ and self.pravila.domaca(a):
                dodaj(self.medijske.nadji(a, avoid, self.cache), self.P_MEDIJ)
            # samo glavna osoba naslova; osoba pomenuta usput nikad ne daje lice vesti
            glavna = glavna_osoba(a)
            if glavna:
                osoba = self._person_photo(glavna, avoid)
                if not osoba and hint.get("foto_osoba") and slika_odgovara(hint["foto_osoba"], a):
                    osoba = self._person_photo(hint["foto_osoba"], avoid)
                if osoba:
                    osoba["osoba"] = glavna
                    dodaj(osoba, self.P_OSOBA)

        # 2. mreza, samo ako je potrebno
        if self.live and najbolji() < self.PRAG_MREZA:
            tema = self._topic_photo(a, avoid)
            # nula rizika (Daniel 9.12.2026): fotografija koja možda prikazuje drugu osobu istog prezimena
            # ne ulazi ni kao slab kandidat; tekst tada dobija stok ilustraciju bez lica ili tipografsku karticu
            if tema and not self._sumnjiv_commons(tema, a):
                dodaj(tema, self.P_TEMA)
        if self.live and not samo_nase and najbolji() < self.PRAG_STOK:
            dodaj(self._unsplash(hint.get("foto_upit_en", "")) or self._pexels(hint.get("foto_upit_en", "")), self.P_STOK)

        # Zakon 4 (Daniel 19.12.2026): nijedna mutna, mala ili amaterska slika. Kandidati redom po oceni,
        # prvi koji prođe proveru kvaliteta; ako nijedan ne prođe, arhivska ilustracija rubrike.
        img = None
        for _, _, kand in sorted(kandidati, reverse=True):
            q = _kv.proceni(kand, self.cfg.root, self.cache) if self.live else None
            if q is not None:
                kand["kvalitet"] = q
            if q is None or q["ok"]:
                img = kand
                break
        if img is None:
            # slab pogodak (jedna usputna reč) vredi samo dok ta slika nije češća od slike rubrike
            img = self.rezerva(a, avoid)
            tacna, tacna_s = self._library(text, a.get("headline", ""), kazna=False, domaca=samo_nase, bez=bez)
            if tacna and tacna_s >= 2 and lib_s < 2:
                # sve slike koje jako odgovaraju već nose srodne vesti: bolje ponoviti najređu od njih nego nevezanu zgradu
                img = tacna
            elif a.get("section") == "sport" and lib_s < 2 and self.pravila.sport_rezerva(a, samo_nase):
                pass    # sport je prepoznat: njegova slika je tačnija od jedne usputne reči
            elif lib and not kandidati and self._puta(lib["src"]) <= self._puta(img["src"]):
                img = lib
            # sve fotografije glavne osobe već nose srodne vesti: najređa od njih je i dalje tačnija od zgrade,
            # ali samo dok nije češća od nje
            osoba = self._person_photo(glavna_osoba(a), frozenset()) if self.live and samo_nase else None
            if osoba and self._puta(osoba["src"]) <= self._puta(img["src"]):
                q = _kv.proceni(osoba, self.cfg.root, self.cache)
                if q is None or q["ok"]:
                    img = {**osoba, **({"kvalitet": q} if q is not None else {})}
        img.setdefault("alt", a["headline"])
        # Zakon 2: gde su lica, da ih nijedan format (naslovna, kartica, sličica) ne preseče
        if self.live and "fokus" not in img:
            img["fokus"] = _fokus.izmeri(img, self.cfg.root, self.cache)
        self._zabelezi(img["src"])
        return img

    def slika_dogadjaja(self, a: dict) -> dict | None:
        """Za već objavljenu vest sa ilustracijom: prava fotografija događaja, ako ju je u međuvremenu objavio neki izvor."""
        if not (self.live and self.pravila.domaca(a)):
            return None
        img = self.medijske.nadji(a, self._siblings_used(a), self.cache)
        if not img or self.pravila.zabranjena(img):
            return None
        q = _kv.proceni(img, self.cfg.root, self.cache)
        if not q or not q["ok"]:
            return None
        img.update({"kvalitet": q, "alt": a["headline"], "fokus": _fokus.izmeri(img, self.cfg.root, self.cache)})
        self._zabelezi(img["src"])
        return img

    def los_kvalitet(self, a: dict) -> bool:
        """Zakon 4: postojeća slika koja ne prolazi proveru kvaliteta (meri se jednom, rezultat ostaje u članku)."""
        img = a.get("image") or {}
        if not img.get("src"):
            return False
        if "kvalitet" not in img:
            img["kvalitet"] = _kv.proceni(img, self.cfg.root, self.cache)
        q = img.get("kvalitet")
        return bool(q) and not q.get("ok", True)

    def pogresna_osoba(self, a: dict) -> bool:
        """Postojeća slika sa licem osobe koja nije glavna osoba naslova (Daniel 19.12.2026): menja se."""
        img = a.get("image") or {}
        return bool(img.get("osoba")) and not img.get("ilustracija") and not slika_odgovara(img["osoba"], a)
