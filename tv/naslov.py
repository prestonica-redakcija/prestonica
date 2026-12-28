"""Naslov i opis 24/7 prenosa prate temu programa.

Kad se promeni ono što je na programu (prenos uživo, snimak sednice, ili samo vesti), server sam menja naslov,
opis i oznake prenosa na kanalu, da ga ljudi nađu u pretrazi („skupština uživo odbor za ...“).

Dozvola: Google OAuth klijent („TVs and Limited Input devices“) iz Daniel-ovog Google projekta.
YT_CLIENT_ID i YT_CLIENT_SECRET su u okruženju, a trajni token (refresh_token) u /data/yt-oauth.json; pravi ga
workflow „Prestonica TV: YouTube dozvola“. Bez toga modul ćuti i ništa ne menja.
Kvota: jedna izmena ≈ 51 jedinica od 10.000 dnevno; menja se samo kad se tema promeni, najčešće na 10 min.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path

import requests

log = logging.getLogger("rezija")

TOKEN = Path(os.environ.get("PODACI", "/data")) / "yt-oauth.json"
API = "https://www.googleapis.com/youtube/v3"
RAZMAK = 600                    # najmanje sekundi između dve izmene
PROVERA = 300                   # na koliko sekundi se proverava da li 24/7 prenos još postoji (1 jedinica kvote)
OBNOVA = 1800                   # najmanje sekundi između dva nova 24/7 prenosa (≈ 100 jedinica kvote)
STRIM_DOGADJAJA = "Prestonica: prenosi događaja"   # drugi ključ (dogadjaji.py), nije 24/7

OZNAKE = ["skupstina uzivo", "skupština srbije uživo", "narodna skupstina uzivo", "skupstina danas", "sednica odbora",
          "narodna skupština", "prestonica", "prestonica tv", "vesti srbija", "srbija danas", "skupstina srbije"]

PODNOZJE = ("Sve vesti: https://prestonica.rs\nX: https://x.com/Prestonicars\n\n"
            "🔔 Pretplatite se i uključite obaveštenja da ne propustite sledeći prenos: https://www.youtube.com/@prestonica?sub_confirmation=1\n\n"
            "{izvor}Izjave učesnika su njihovi stavovi, ne stavovi Prestonice.\n\n"
            "#SkupštinaUživo #NarodnaSkupština #Prestonica")


def broj_datum(t: datetime) -> str:
    return f"{t.day}. {t.month}. {t.year}."


def skrati(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", t or "").strip(" -|:")
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0].rstrip(" ,-–:") + "…"


class Naslov:
    def __init__(self, claude=None):
        self.claude = claude                 # fn(prompt, model, maks) -> dict | None, za temu iz dnevnog reda
        self.kljuc, self.poslednje, self.pristup, self.istice = None, 0.0, None, 0.0
        self.id, self.teme = None, {}
        self.provereno, self.obnovljeno = 0.0, 0.0
        self.iskljuci = lambda: set()        # prenosi događaja (dogadjaji.py): njih ne diramo
        self.cid, self.tajna = os.environ.get("YT_CLIENT_ID"), os.environ.get("YT_CLIENT_SECRET")

    def spreman(self) -> bool:
        return bool(self.cid and self.tajna and TOKEN.exists())

    # ------------------------------------------------------------ YouTube
    def _token(self) -> str:
        if self.pristup and time.time() < self.istice - 60:
            return self.pristup
        rt = json.loads(TOKEN.read_text())["refresh_token"]
        r = requests.post("https://oauth2.googleapis.com/token", timeout=20, data={
            "client_id": self.cid, "client_secret": self.tajna, "refresh_token": rt, "grant_type": "refresh_token"})
        r.raise_for_status()
        j = r.json()
        self.pristup, self.istice = j["access_token"], time.time() + j.get("expires_in", 3600)
        return self.pristup

    def _prenos(self, h: dict, status: str = "active") -> str | None:
        r = requests.get(f"{API}/liveBroadcasts", headers=h, timeout=20,
                         params={"part": "id", "broadcastStatus": status, "broadcastType": "all", "maxResults": 10})
        r.raise_for_status()
        it = [x["id"] for x in r.json().get("items") or [] if x["id"] not in self.iskljuci()]
        return it[0] if it else None

    def _glavni_strim(self, h: dict) -> str | None:
        """Ključ na koji emiter šalje 24/7 program (svaki strim kanala osim onog za događaje)."""
        r = requests.get(f"{API}/liveStreams", headers=h, timeout=20,
                         params={"part": "id,snippet,status", "mine": "true", "maxResults": 20})
        r.raise_for_status()
        it = [x for x in r.json().get("items") or [] if x["snippet"].get("title") != STRIM_DOGADJAJA]
        it.sort(key=lambda x: x["status"].get("streamStatus") != "active")   # aktivan (emiter šalje) prvi
        return os.environ.get("GLAVNI_STRIM") or (it[0]["id"] if it else None)

    def _obnovi(self, h: dict) -> str | None:
        """24/7 prenos je završen (npr. YouTube ga je zatvorio posle prekida signala pri restartu):
        pravi novi javni prenos na istom ključu. Bez automatskog gašenja, da ga sledeći kratak prekid ne zatvori."""
        if time.time() - self.obnovljeno < OBNOVA:
            return None
        self.obnovljeno = time.time()
        sid = self._glavni_strim(h)
        if not sid:
            log.info("Naslov prenosa: nema ključa za 24/7 prenos")
            return None
        sada = datetime.now()
        n = f"PRESTONICA TV UŽIVO: vesti dana {broj_datum(sada)} – Skupština, Beograd, Srbija"
        r = requests.post(f"{API}/liveBroadcasts", headers=h, timeout=20,
                          params={"part": "id,snippet,status,contentDetails"}, json={
            "snippet": {"title": n, "description": "🔴 Prestonica TV 24/7.\n\n" + PODNOZJE.format(izvor=""),
                        "scheduledStartTime": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
            "contentDetails": {"enableAutoStart": True, "enableAutoStop": False, "enableDvr": True,
                               "recordFromStart": True, "latencyPreference": "normal",
                               "monitorStream": {"enableMonitorStream": False}}})
        r.raise_for_status()
        bid = r.json()["id"]
        r = requests.post(f"{API}/liveBroadcasts/bind", headers=h, timeout=20,
                          params={"id": bid, "part": "id,contentDetails", "streamId": sid})
        r.raise_for_status()
        log.warning("Naslov prenosa: 24/7 prenos nije postojao, napravljen novi %s", bid)
        self.kljuc = None                     # sledeći korak upisuje pravi naslov za ono što je na programu
        return bid

    def proveri(self) -> str | None:
        """Postoji li aktivan 24/7 prenos; ako ne postoji, pravi novi. Vraća njegov id."""
        h = {"Authorization": f"Bearer {self._token()}"}
        aktivan = self._prenos(h)
        if not aktivan:
            # novi prenos još čeka signal (autoStart): ne pravi drugi, nego ga pusti uživo
            ceka = self._prenos(h, "upcoming")
            if ceka:
                # signal je već stizao kad je prenos vezan, pa autoStart ne okida; uživo ide preko „testing“
                for korak in ("testing", "live"):
                    r = requests.post(f"{API}/liveBroadcasts/transition", headers=h, timeout=20,
                                      params={"id": ceka, "broadcastStatus": korak, "part": "id,status"})
                    log.info("Naslov prenosa: prenos %s čeka, prelazak %s: %s %s", ceka, korak, r.status_code,
                             "" if r.ok else r.text[:200])
                    if korak == "testing" and r.ok:
                        time.sleep(15)        # YouTube traži nekoliko sekundi u testing pre prelaska uživo
                return ceka
        if self.id and aktivan != self.id:
            self.id = None                    # zapamćeni prenos je završen
        self.id = self.id or aktivan or self._obnovi(h)
        return self.id

    def _upisi(self, naslov: str, opis: str, oznake: list[str]):
        h = {"Authorization": f"Bearer {self._token()}"}
        self.id = self.id or self.proveri()   # isto kao provera: ne pravi novi dok jedan čeka
        if not self.id:
            raise RuntimeError("nema aktivnog prenosa na kanalu")
        body = {"id": self.id, "snippet": {"title": naslov, "description": opis, "categoryId": "25",
                                           "tags": oznake, "defaultLanguage": "sr", "defaultAudioLanguage": "sr"}}
        r = requests.put(f"{API}/videos", params={"part": "snippet"}, headers=h, json=body, timeout=20)
        if r.status_code == 404:              # prenos je ponovo pokrenut pod novim id-jem
            self.id = None
        r.raise_for_status()

    # ------------------------------------------------------------ tema
    def _tema(self, naslov: str, opis: str) -> dict:
        """Kratka, pretraživa tema iz zvaničnog naslova i dnevnog reda (jednom po događaju)."""
        k = naslov + "|" + opis[:200]
        if k in self.teme:
            return self.teme[k]
        t = {"tema": naslov, "oznake": []}
        if self.claude and (opis.strip() or len(naslov) > 50 or not re.search(r"[čćžšđ\u0400-\u04FF]", naslov, re.I)):
            j = self.claude(
                "Zvanični naslov i opis prenosa (Narodna skupština Srbije, Skupština grada Beograda, Evropski parlament "
                "ili druga zvanična institucija; može biti na stranom jeziku):\n"
                f"NASLOV: {naslov}\nOPIS: {opis[:2500]}\n\n"
                "Napiši temu za naslov YouTube prenosa NA SRPSKOM jeziku (prevedi ako je na stranom), latinicom, ekavski, "
                "samo činjenice iz teksta, bez izmišljanja: "
                "ko (koji odbor) i o čemu (najvažnija tačka dnevnog reda, konkretno: zakon, ime, broj). "
                'Vrati JSON {"tema": "do 70 znakova, npr. Odbor za pravosuđe o 49 pomilovanja", '
                '"oznake": ["do 6 kratkih oznaka za pretragu, malim slovima"]}.',
                "claude-haiku-5-5", 400) or {}
            if j.get("tema"):
                t = {"tema": str(j["tema"]), "oznake": [str(x)[:30] for x in (j.get("oznake") or [])][:6]}
        self.teme[k] = t
        return t

    def predlog(self, stanje: str, dog: dict | None, sledeci: dict | None, red: list[dict], sada: datetime):
        """(ključ, naslov, opis, oznake) za ono što je sada glavno na programu."""
        oz = list(OZNAKE)
        izvor = ""
        if dog and stanje in ("uzivo", "vesti", "rezime", "posle", "najava") and not dog.get("snimak"):
            t = self._tema(dog.get("naslov", ""), dog.get("opis", ""))
            ust = (dog.get("kratko") or "Narodna skupština").upper()
            pre, posle = f"{ust} UŽIVO: ", f" | {broj_datum(sada)}"
            n = pre + skrati(t["tema"], 100 - len(pre) - len(posle) - (7 if stanje == "najava" else 0)) + posle
            if stanje == "najava":
                n = f"USKORO {n}"
            prvi = f"🔴 Uživo: {dog.get('kratko', '')}, {broj_datum(sada)}. {t['tema']}."
            izvor = f"Izvor signala: zvanični prenos ({dog.get('izvor') or 'Narodna skupština'}).\n"
            kljuc = "u:" + dog.get("naslov", "")
        elif dog and dog.get("snimak"):
            t = self._tema(dog.get("naslov", ""), dog.get("opis", ""))
            dan = dog.get("datum_broj") or broj_datum(sada)
            ust = (dog.get("kratko") or "Narodna skupština").upper()
            pre, posle = f"SNIMAK – {ust}: ", f" | {dan}"
            n = pre + skrati(t["tema"], 100 - len(pre) - len(posle)) + posle
            prvi = f"🔴 Prestonica TV 24/7. Sada: snimak sednice, {dog.get('kratko', '')}, {dan} {t['tema']}."
            izvor = f"Izvor snimka: zvanični snimak ({dog.get('izvor') or 'Narodna skupština'}).\n"
            kljuc = "s:" + dog.get("naslov", "")
        else:
            t = {"oznake": []}
            n = f"PRESTONICA TV UŽIVO: vesti dana {broj_datum(sada)} – Skupština, Beograd, Srbija"
            prvi = (f"🔴 Prestonica TV 24/7: vesti dana {broj_datum(sada)}, Dnevnik Prestonice i snimci sednica. "
                    "Kad Skupština zaseda, prenos uživo sa titlovima.")
            kljuc = "v:" + sada.date().isoformat()
        program = []
        if sledeci:
            program.append(f"• uskoro uživo: {sledeci.get('naslov', '')}")
        program += [f"• snimak: {r.get('kratko', '')}, {r.get('naslov', '')} ({r.get('datum', '')})" for r in red[:4]]
        program.append("• Dnevnik Prestonice u 19:30, reprize u neparne sate u :30")
        opis = (f"{prvi}\n\nNa programu:\n" + "\n".join(program) +
                "\n\nTitlovi na srpskom uživo, za svakog govornika.\n\n" + PODNOZJE.format(izvor=izvor))
        oz = list(dict.fromkeys(t.get("oznake", []) + oz))
        while len(",".join(oz)) > 450:
            oz.pop()
        return kljuc, n[:100], opis[:4900], oz

    def korak(self, stanje: str, dog: dict | None, sledeci: dict | None, red: list[dict], sada: datetime):
        if not self.spreman():
            return
        if time.time() - self.provereno > PROVERA:
            self.provereno = time.time()
            try:
                self.proveri()
            except Exception as e:
                log.info("Naslov prenosa: provera 24/7 prenosa: %s", e)
        if stanje in ("dnevnik", "petlja") and self.kljuc and self.kljuc.startswith("u:"):
            # dnevnik ili kratka pauza ne menjaju naslov prenosa uživo dok ne krene nešto drugo;
            # naslov „SNIMAK“ se ne drži: čim snimak ne ide, vraća se naslov 24/7 programa
            if not (stanje == "petlja" and time.time() - self.poslednje > 3600):
                return
        if time.time() - self.poslednje < RAZMAK:
            return
        try:
            kljuc, n, opis, oz = self.predlog(stanje, dog, sledeci, red, sada)
            if kljuc == self.kljuc:
                return
            self.poslednje = time.time()
            self._upisi(n, opis, oz)
            self.kljuc = kljuc
            log.info("Naslov prenosa: %s", n)
        except Exception as e:
            log.info("Naslov prenosa: %s", e)
