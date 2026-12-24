"""Do 3 istovremena prenosa Skupštine (kao Glas Srbije): pored onog koji ide na Prestonica TV program,
svaki drugi odbor sa sajta Skupštine dobija svoj YouTube prenos na kanalu @prestonica (i na X, ako postoji
ključ za to mesto).

Dodatni prenosi su čist zvanični signal iz sale (bez naše grafike i titla): ffmpeg samo prepakuje HLS sa
sajta (-c copy) na poseban, trajni YouTube ključ za to mesto, pa skoro ne troši procesor. YouTube prenos se
zakazuje i otvara preko API-ja (isti naslov, opis i sličica kao prenosi događaja, dogadjaji.py), a posle kraja
ostaje kao snimak "SNIMAK – …".

PARALELNI = broj dodatnih mesta (podrazumevano 2, znači ukupno 3 prenosa; 0 isključuje).
X_STREAM_KEY_2, X_STREAM_KEY_3: ključevi X izvora "Prestonica prenos 2/3" (neobavezno).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import skupstina_prenosi as NS
import x_uzivo
from x_prenos import obavesti

log = logging.getLogger("rezija")

PODACI = Path(os.environ.get("PODACI", "/data"))
STANJE = PODACI / "paralelni.json"
MESTA = max(0, int(os.environ.get("PARALELNI", "2") or 0))
X_ADRESA = os.environ.get("X_RTMP_URL", "rtmps://a.live.x.com/x").rstrip("/")
POSLE = 180          # sekundi bez signala pre zatvaranja (kratak prekid ne zatvara prenos)


def x_kljuc(mesto: int) -> str:
    return (os.environ.get(f"X_STREAM_KEY_{mesto}") or "").strip()


class Paralelni:
    def __init__(self, dg, xu=None):
        self.xu = xu                           # x_uzivo.XUzivo: pokreće prenose na X-u bez klika
        self.dg = dg                           # dogadjaji.Dogadjaji: API, naslov, opis, sličica
        try:
            self.d = json.loads(STANJE.read_text())
        except Exception:
            self.d = {}
        self.d.setdefault("strim", {})         # mesto -> trajni YouTube strim
        self.d.setdefault("aktivni", {})       # mesto -> prenos koji sada ide
        self.proc: dict[str, dict[str, subprocess.Popen]] = {}
        self.greska_t = 0.0

    def _sacuvaj(self):
        tmp = STANJE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1))
        tmp.replace(STANJE)

    def _strim(self, m: str) -> dict:
        s = self.d["strim"].get(m)
        if not s:
            j = self.dg._api("POST", "liveStreams", params={"part": "snippet,cdn,contentDetails"}, json={
                "snippet": {"title": f"Prestonica: paralelni prenos {m}"},
                "cdn": {"ingestionType": "rtmp", "resolution": "variable", "frameRate": "variable"},
                "contentDetails": {"isReusable": True}})
            ii = j["cdn"]["ingestionInfo"]
            s = {"id": j["id"], "adresa": ii["ingestionAddress"], "ime": ii["streamName"]}
            self.d["strim"][m] = s
            self._sacuvaj()
            log.info("Paralelni: napravljen strim za mesto %s", m)
        return s

    # ------------------------------------------------------------ jedan prenos
    def _otvori(self, m: str, src: dict):
        poc = datetime.now(timezone.utc)
        x = {"src": src["id"], "fajl": src["fajl"], "naslov": src["naslov"], "kratko": src["kratko"],
             "izvor": src["izvor"], "pocetak": poc.isoformat(), "dnevni_red": [], "cist": True}
        x["tema"] = self.dg._tema(src)
        s = self._strim(m)
        privatnost = {"javno": "public", "neizlistano": "unlisted", "privatno": "private"}.get(
            os.environ.get("DOGADJAJI", "javno").lower(), "public")
        j = self.dg._api("POST", "liveBroadcasts", params={"part": "snippet,status,contentDetails"}, json={
            "snippet": {"title": self.dg._naslov(x), "description": self._opis(x),
                        "scheduledStartTime": poc.strftime("%Y-%m-%dT%H:%M:%SZ")},
            "status": {"privacyStatus": privatnost, "selfDeclaredMadeForKids": False},
            "contentDetails": {"enableAutoStart": True, "enableAutoStop": True, "enableDvr": True,
                               "recordFromStart": True, "latencyPreference": "normal"}})
        x["bid"] = j["id"]
        self.dg._api("POST", "liveBroadcasts/bind", params={"id": x["bid"], "part": "id", "streamId": s["id"]})
        try:
            self.dg._api("PUT", "videos", params={"part": "snippet"}, json={"id": x["bid"], "snippet": {
                "title": self.dg._naslov(x), "description": self._opis(x), "categoryId": "25",
                "defaultLanguage": "sr", "defaultAudioLanguage": "sr"}})
            self.dg._postavi_slicicu(x, f"UŽIVO {poc.astimezone(ZoneInfo('Europe/Belgrade')):%H:%M}")
        except Exception as e:
            log.info("Paralelni sličica/opis: %s", e)
        self.d["aktivni"][m] = x
        self._sacuvaj()
        log.info("Paralelni: mesto %s, prenos %s: %s", m, x["bid"], self.dg._naslov(x))

    def _opis(self, x: dict) -> str:
        o = self.dg._opis(x)
        return o.replace("Prenos bez izmena; dodati su logo, titl i obaveštenja.", "Prenos bez izmena.").replace(
            "Titl na srpskom pravimo uživo, reč po reč. Strani govornici imaju srpski prevod.\n\n", "")

    def _pusti(self, m: str, url: str):
        """Pokreće (ili ponovo pokreće) samo izlaze koji ne rade: YouTube i X svaki svojim ffmpeg-om.
        Tee sa HLS ulazom ne može u FLV (oznaka kodeka iz MPEG-TS), a i pad X-a ne sme da obori YouTube."""
        s = self.d["strim"][m]
        ciljevi = {"yt": f"{s['adresa']}/{s['ime']}"}
        if x_kljuc(int(m)):
            ciljevi["x"] = f"{X_ADRESA}/{x_kljuc(int(m))}"
            x = self.d["aktivni"].get(m) or {}
            if x_uzivo.NACIN == "rucno" and not x.get("obavesten"):
                x["obavesten"] = True
                obavesti(f"Uživo na X ({m}): pritisni Go Live", f"{x_uzivo.naziv(x)}: signal je na izvoru "
                         f"„Prestonica prenos {m}”. Otvori Live Studio, New Livestream, izvor {m}, Go Live.")
        radi = self.proc.setdefault(m, {})
        for ime, cilj in ciljevi.items():
            p = radi.get(ime)
            if p and p.poll() is None:
                continue
            radi[ime] = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-loglevel", "error", "-reconnect", "1", "-reconnect_streamed", "1",
                 "-reconnect_delay_max", "10", "-i", url, "-map", "0:v:0", "-map", "0:a:0", "-c", "copy",
                 "-f", "flv", cilj],
                stdout=subprocess.DEVNULL, stderr=open(PODACI / f"paralelni-{m}-{ime}.log", "ab"))

    def _radi(self, m: str) -> bool:
        return all(p.poll() is None for p in (self.proc.get(m) or {}).values()) and bool(self.proc.get(m))

    def _zatvori(self, m: str):
        for p in (self.proc.pop(m, None) or {}).values():
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:
                    p.kill()
        x = self.d["aktivni"].pop(m, None)
        self._sacuvaj()
        if not x:
            return
        try:
            self.dg._api("POST", "liveBroadcasts/transition", params={"id": x["bid"], "broadcastStatus": "complete",
                                                                       "part": "status"})
        except Exception as e:
            log.info("Paralelni kraj (verovatno već zatvoren): %s", e)
        try:
            self.dg._api("PUT", "videos", params={"part": "snippet"}, json={"id": x["bid"], "snippet": {
                "title": self.dg._naslov(x, "SNIMAK"), "description": self._opis(x), "categoryId": "25",
                "defaultLanguage": "sr", "defaultAudioLanguage": "sr"}})
        except Exception as e:
            log.info("Paralelni posle kraja: %s", e)
        log.info("Paralelni: mesto %s završeno, %s ostaje kao snimak", m, x["bid"])

    # ------------------------------------------------------------ krug (režija, ~20 s)
    def ids(self) -> set[str]:
        return {x["bid"] for x in self.d["aktivni"].values() if x.get("bid")}

    def korak(self, na_programu: dict | None):
        try:
            self._korak(na_programu)
        finally:
            self._uskladi_x()

    def _uskladi_x(self):
        if not self.xu:
            return
        for k in range(2, 2 + MESTA):
            x = self.d["aktivni"].get(str(k))
            if x and x_kljuc(k):
                self.xu.postavi(k, x["fajl"], x_uzivo.naziv(x))
            else:
                self.xu.skloni(k)

    def _korak(self, na_programu: dict | None):
        if not MESTA or not self.dg.aktivan():
            for m in list(self.d["aktivni"]):
                self._zatvori(m)
            return
        sve = [n for n in NS.uzivo() if n.get("potvrdjen")]
        glavni = (na_programu or {}).get("fajl") or (na_programu or {}).get("id")
        po_fajlu = {n["fajl"]: n for n in sve if n["fajl"] != glavni and n["id"] != glavni}
        sad = time.time()
        # 1) postojeći: radi dok ima signala; bez signala POSLE sekundi -> zatvori
        for m, x in list(self.d["aktivni"].items()):
            n = po_fajlu.pop(x["fajl"], None)
            if n:
                x["vidjen"] = sad
                if not self._radi(m):
                    self._pusti(m, n["url"])      # (ponovo) sa svežom adresom sa sajta
            elif sad - x.get("vidjen", sad) > POSLE or (glavni and x["fajl"] == glavni):
                self._zatvori(m)
        # 2) novi odbori na slobodna mesta, po prednosti
        if sad - self.greska_t < 900:
            return
        slobodna = [str(k) for k in range(2, 2 + MESTA) if str(k) not in self.d["aktivni"]]
        for n in sorted(po_fajlu.values(), key=lambda n: n["prednost"]):
            if not slobodna:
                break
            m = slobodna.pop(0)
            try:
                self._otvori(m, n)
                self.d["aktivni"][m]["vidjen"] = sad
                self._pusti(m, n["url"])
            except Exception as e:
                self.greska_t = sad
                log.info("Paralelni otvaranje: %s", e)
                break
