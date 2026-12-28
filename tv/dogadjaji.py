"""Poseban YouTube prenos za svaki događaj, pored 24/7 kanala (kao Glas Srbije).

Kad zvanični kanal (Skupština, Grad...) zakaže prenos, server na kanalu @prestonica zakaže svoj prenos za isto
vreme: naš naslov po formuli, opis sa programom i sličica po šablonu. YouTube ga prikazuje u tabu Uživo kao
„Zakazano za …“ i šalje obaveštenja pretplatnicima.

Kad događaj krene (ili 10 min ranije, dok ide naša najava), isti program koji ide na 24/7 kanal ide i na ovaj
prenos: emiter šalje sliku i na udp://127.0.0.1:5000, a ovde ffmpeg to prosleđuje (bez ponovnog kodiranja) na
drugi YouTube ključ. Kad se događaj završi, prenos se zatvara i ostaje na kanalu kao snimak, sa naslovom
„SNIMAK – …“ i sličicom sa kadrom iz sale.

Režim: DOGADJAJI = javno | neizlistano | privatno | 0 (isključeno). Bez Google dozvole (naslov.py) ćuti.
Kvota: oko 350 jedinica po događaju od 10.000 dnevno.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

log = logging.getLogger("rezija")

PODACI = Path(os.environ.get("PODACI", "/data"))
STANJE = PODACI / "dogadjaji.json"
API = "https://www.googleapis.com/youtube/v3"
MOD = (os.environ.get("DOGADJAJI") or "javno").lower()
UDP = os.environ.get("DOGADJAJI_UDP", "udp://127.0.0.1:5000")
FONTOVI = Path(__file__).resolve().parent / "program" / "fonts" / "fonts.css"
TZ = ZoneInfo("Europe/Belgrade")
UNAPRED = timedelta(hours=24)       # zakazujemo događaje koji počinju u narednih 24 h
RANIJE = timedelta(minutes=10)      # prenos događaja kreće toliko pre početka (naša najava)
KASNI = timedelta(minutes=45)       # izvor nije krenuo toliko posle zakazanog početka -> odustajemo
POSLE_SNIMAK = 20 * 60               # za snimak sednice: Dnevnik ili kratka vest između delova
REPRIZE = (os.environ.get("DOGADJAJI_REPRIZE") or "ne").lower() in ("da", "1", "true")  # reprize bez sopstvenog prenosa
POSLE = 180                         # sekundi čekanja posle kraja izvora pre zatvaranja (kratak prekid signala)
PRIVATNOST = {"javno": "public", "neizlistano": "unlisted", "privatno": "private"}


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def datum(t: datetime) -> str:
    t = t.astimezone(TZ)
    return f"{t.day}. {t.month}. {t.year}."


def skrati(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", t or "").strip(" -|:")
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0].rstrip(" ,-–:") + "…"


class Dogadjaji:
    def __init__(self, nsl, claude=None):
        self.nsl, self.claude = nsl, claude          # nsl: naslov.Naslov (Google dozvola), claude(prompt, model, maks)
        try:
            self.d = json.loads(STANJE.read_text())
        except Exception:
            self.d = {}
        self.d.setdefault("dog", {})
        self.d.setdefault("zatvori", {})              # bid -> vreme: prenosi koje YouTube još nije zatvorio
        self.relej: subprocess.Popen | None = None
        self.relej_za: str | None = None
        self.bez_izvora: float | None = None
        self.greska_t = 0.0                           # posle greške API-ja ne zakazujemo 15 min (kvota)

    # ------------------------------------------------------------ pomoćno
    def aktivan(self) -> bool:
        return MOD in PRIVATNOST and self.nsl.spreman()

    def ids(self) -> set[str]:
        """Id-jevi naših prenosa događaja (naslov.py ih ne dira; on menja samo 24/7 prenos)."""
        return {x["bid"] for x in self.d["dog"].values() if x.get("bid")}

    def _sacuvaj(self):
        tmp = STANJE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1))
        tmp.replace(STANJE)

    def _api(self, metod: str, put: str, **kw) -> dict:
        kw.setdefault("timeout", 30)
        h = kw.pop("headers", {})
        h["Authorization"] = f"Bearer {self.nsl._token()}"
        url = put if put.startswith("http") else f"{API}/{put}"
        r = requests.request(metod, url, headers=h, **kw)
        if r.status_code >= 400:
            # telo greške nikad ne sadrži ključ strima; dovoljno je za dijagnozu
            raise RuntimeError(f"{metod} {put.split('?')[0]}: {r.status_code} {r.text[:300]}")
        return r.json() if r.content else {}

    def _strim(self) -> str:
        """Drugi YouTube ključ (trajni, za sve događaje). Vraća rtmp adresu; ključ se ne loguje."""
        s = self.d.get("strim") or {}
        if not s.get("id"):
            j = self._api("POST", "liveStreams", params={"part": "snippet,cdn,contentDetails"}, json={
                "snippet": {"title": "Prestonica: prenosi događaja"},
                "cdn": {"ingestionType": "rtmp", "resolution": "variable", "frameRate": "variable"},
                "contentDetails": {"isReusable": True}})
            ii = j["cdn"]["ingestionInfo"]
            s = {"id": j["id"], "adresa": ii["ingestionAddress"], "ime": ii["streamName"]}
            self.d["strim"] = s
            self._sacuvaj()
            log.info("Događaji: napravljen drugi strim %s", s["id"])
        return f"{s['adresa']}/{s['ime']}"

    # ------------------------------------------------------------ tema, naslov, opis
    def _tema(self, src: dict) -> dict:
        naslov, opis = src.get("naslov", ""), src.get("opis", "")
        t = {"udica": skrati(naslov, 40).upper(), "sta": "", "red1": skrati(naslov, 18), "red2": ""}
        if self.claude:
            try:
                j = self.claude(
                    "Zvanični naslov i opis prenosa (Narodna skupština Srbije, Skupština grada Beograda, Evropski "
                    "parlament ili druga zvanična institucija; može biti na stranom jeziku ili ćirilici):\n"
                    f"NASLOV: {naslov}\nOPIS: {opis[:2500]}\n\n"
                    "Napravi pakovanje za YouTube prenos, NA SRPSKOM, latinicom, ekavski, samo činjenice iz teksta, "
                    "bez izmišljanja i bez ocena. Tema prodaje, ne institucija: najkonkretnija stvar sa dnevnog reda "
                    "(zakon, broj, ime). Vrati JSON:\n"
                    '{"udica": "2 do 4 reči, ono najvažnije, npr. BUDŽET BEOGRADA 2027", '
                    '"sta": "do 50 znakova, šta se tačno radi, sa imenima, npr. odbornici o rebalansu i budžetu", '
                    '"red1": "prvi red sličice, 1 do 2 reči, npr. Budžet", '
                    '"red2": "drugi red sličice, do 16 znakova, npr. Beograda 2027"}',
                    "claude-haiku-5-5", 400) or {}
                if j.get("udica"):
                    t = {k: str(j.get(k) or "").strip() for k in ("udica", "sta", "red1", "red2")}
                    t["ok"] = True
            except Exception as e:
                log.info("Događaji tema: %s", e)
        t["udica"] = skrati(t["udica"], 40).upper()
        return t

    def _naslov(self, x: dict, prefiks: str | None = None) -> str:
        prefiks = prefiks or ("PRENOS" if x.get("snimak") else "UŽIVO")
        t, poc = x["tema"], _dt(x.get("original") or x["pocetak"])
        rep = f" | {x.get('kratko') or 'Uživo'}, {datum(poc)}"
        glava = f"{prefiks} – {t['udica']}"
        sredina = (": " + skrati(t["sta"], max(0, 100 - len(glava) - len(rep) - 2))) if t.get("sta") and len(glava) + len(rep) < 90 else ""
        return (glava + sredina + rep)[:100]

    def _opis(self, x: dict, snimak: bool = False) -> str:
        poc = _dt(x["pocetak"]).astimezone(TZ)
        red = [r for r in (x.get("dnevni_red") or [])][:6]
        orig = _dt(x["original"]).astimezone(TZ) if x.get("original") else None
        prvi = (f"Snimak prenosa: {x.get('kratko', '')}, {datum(orig or poc)}" if snimak else
                f"Prenos snimka: {x.get('kratko', '')}, {datum(orig).rstrip('.')}" if orig else
                f"Uživo: {x.get('kratko', '')}, {datum(poc)} u {poc:%H:%M}") + ". " + ((x['tema'].get('sta') or x.get('naslov', ''))[:1].upper() + (x['tema'].get('sta') or x.get('naslov', ''))[1:]).rstrip(".") + "."
        delovi = [prvi, "Prestonica TV uživo 24/7: https://www.youtube.com/@prestonica/live"]
        if red:
            delovi.append("DNEVNI RED\n" + "\n".join(f"• {r}" for r in red))
        delovi += [
            "Titl na srpskom pravimo uživo, reč po reč. Strani govornici imaju srpski prevod.",
            "🔔 Pretplatite se i uključite obaveštenja da ne propustite sledeći prenos: https://www.youtube.com/@prestonica?sub_confirmation=1",
            f"Izvor signala: zvanični prenos ({x.get('izvor') or 'zvanični kanal'}). Prenos bez izmena; dodati su logo, "
            "titl i obaveštenja. Izjave učesnika su njihovi stavovi, ne stavovi Prestonice.",
            "Sve vesti: https://prestonica.rs\n\n#Prestonica #SkupštinaUživo #Srbija"]
        return "\n\n".join(delovi)[:4900]

    # ------------------------------------------------------------ sličica
    def slicica_png(self, traka: str, red1: str, red2: str, dole: str, kadar: Path | None = None) -> bytes:
        """Šablon: crvena traka gore levo, tema belo + žuto, crvena traka dole, logo. Crta Chromium (naši fontovi)."""
        e = html.escape
        poz = (f"background:linear-gradient(90deg,rgba(6,10,26,.96) 0%,rgba(6,10,26,.78) 48%,rgba(6,10,26,.15) 100%),"
               f"url('{kadar.as_uri()}') center/cover" if kadar else
               "background:radial-gradient(circle at 78% 45%,#33467a,#0c1536 68%)")
        logo = "" if kadar else '<div class="krug">P<i></i></div>'
        dug = max(len(red1), len(red2))
        vel = 132 if dug <= 9 else 112 if dug <= 12 else 94 if dug <= 15 else 80
        stranica = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="{FONTOVI.as_uri()}">
<style>html,body{{margin:0;width:1280px;height:720px;overflow:hidden}}
.s{{position:relative;width:1280px;height:720px;{poz};color:#fff;font-family:"Inter Tight",sans-serif}}
.tr{{position:absolute;left:0;top:52px;background:#e2213b;font:900 64px/1 "Inter Tight";padding:14px 34px 14px 40px}}
.tx{{position:absolute;left:52px;top:190px;width:760px;font:900 {vel}px/.98 "Inter Tight";text-transform:uppercase;text-shadow:0 4px 18px rgba(0,0,0,.5)}}
.tx b{{display:block;color:#ffd60a;font-weight:900}}
.do{{position:absolute;left:52px;bottom:58px;background:#e2213b;font:800 40px/1 "Inter Tight";padding:10px 20px}}
.krug{{position:absolute;right:90px;top:150px;width:400px;height:400px;border-radius:50%;background:#fff;color:#0c1536;
display:grid;place-items:center;font:900 250px/1 "Inter Tight"}}
.krug i{{position:absolute;right:92px;bottom:118px;width:44px;height:44px;border-radius:50%;background:#e2213b}}
.lg{{position:absolute;right:44px;bottom:44px;width:96px;height:96px;border-radius:50%;background:#fff;color:#0c1536;
display:grid;place-items:center;font:900 60px/1 "Inter Tight"}}</style></head><body><div class="s">
<div class="tr">{e(traka)}</div><div class="tx">{e(red1)}<b>{e(red2)}</b></div><div class="do">{e(dole)}</div>
{logo or '<div class="lg">P</div>'}</div></body></html>"""
        with tempfile.TemporaryDirectory() as d:
            f, png = Path(d) / "s.html", Path(d) / "s.png"
            f.write_text(stranica)
            subprocess.run([os.environ.get("CHROMIUM", "chromium"), "--headless=new", "--no-sandbox", "--disable-gpu",
                            "--hide-scrollbars", "--force-device-scale-factor=1", "--window-size=1280,720",
                            "--allow-file-access-from-files", "--virtual-time-budget=4000",
                            f"--user-data-dir={d}/p", f"--screenshot={png}", f.as_uri()],
                           capture_output=True, timeout=60)
            return png.read_bytes()

    def _postavi_slicicu(self, x: dict, traka: str, kadar: Path | None = None):
        t, poc = x["tema"], _dt(x["pocetak"])
        dole = f"{x.get('kratko') or 'Uživo'} · {poc.astimezone(TZ).day}. {poc.astimezone(TZ).month}."
        slika = self.slicica_png(traka, t.get("red1") or t["udica"], t.get("red2") or "", dole, kadar)
        self._api("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                  params={"videoId": x["bid"], "uploadType": "media"}, data=slika, headers={"Content-Type": "image/png"})

    def _kadar(self, sid: str) -> Path | None:
        """Kadar iz sale (poslednji snimljeni deo), za sličicu posle početka."""
        delovi = sorted((PODACI / "snimak" / sid).glob("d*.ts"))
        if len(delovi) < 3:
            return None
        out = PODACI / "snimak" / sid / "kadar.jpg"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(delovi[-2]), "-frames:v", "1",
                        "-vf", "scale=1280:-2", str(out)], timeout=30)
        return out if out.exists() else None

    # ------------------------------------------------------------ zakazivanje
    def zakazi(self, src: dict, dnevni_red: list[str] | None = None):
        poc = src.get("pocetak") or datetime.now(timezone.utc)
        if poc < datetime.now(timezone.utc):
            poc = datetime.now(timezone.utc) + timedelta(minutes=1)
        x = {"src": src["id"], "naslov": src.get("naslov", ""), "kratko": src.get("kratko", ""),
             "izvor": src.get("izvor", ""), "pocetak": poc.isoformat(), "dnevni_red": dnevni_red or [],
             "napravljen": datetime.now(timezone.utc).isoformat()}
        if src.get("snimak"):                  # snimak sednice koji ide na programu: nije uživo, naslov kaže PRENOS
            x["snimak"], x["original"] = True, src.get("kad")
        x["tema"] = self._tema(src)
        j = self._api("POST", "liveBroadcasts", params={"part": "snippet,status,contentDetails"}, json={
            "snippet": {"title": self._naslov(x), "description": self._opis(x),
                        "scheduledStartTime": poc.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
            "status": {"privacyStatus": PRIVATNOST[MOD], "selfDeclaredMadeForKids": False},
            "contentDetails": {"enableAutoStart": True, "enableAutoStop": True, "enableDvr": True,
                               "recordFromStart": True, "latencyPreference": "normal"}})
        x["bid"] = j["id"]
        x["privatnost"] = (j.get("status") or {}).get("privacyStatus")
        self.d["dog"][src["id"]] = x
        self._sacuvaj()
        log.info("Događaji: zakazan %s (%s) za %s: %s", x["bid"], x["privatnost"], poc.astimezone(TZ).strftime("%d.%m. %H:%M"),
                 self._naslov(x))
        try:
            self._api("PUT", "videos", params={"part": "snippet"}, json={"id": x["bid"], "snippet": {
                "title": self._naslov(x), "description": self._opis(x), "categoryId": "25",
                "defaultLanguage": "sr", "defaultAudioLanguage": "sr"}})
            self._postavi_slicicu(x, "PRENOS" if x.get("snimak") else f"UŽIVO {poc.astimezone(TZ):%H:%M}")
        except Exception as e:
            log.info("Događaji sličica/opis: %s", e)

    # ------------------------------------------------------------ relej
    def _pokreni_relej(self, x: dict):
        url = self._strim()
        if not x.get("vezan"):
            self._api("POST", "liveBroadcasts/bind", params={"id": x["bid"], "part": "id,contentDetails",
                                                              "streamId": self.d["strim"]["id"]})
            x["vezan"] = True
        self._zaustavi_relej()
        if self._zatvori_ostale(x["bid"]):
            time.sleep(15)   # ključ mora kratko da ostane bez signala da bi YouTube sam pokrenuo novi prenos
        self.relej = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-fflags", "+genpts",
             # fifo_size je u paketima od 188 bajtova: 100000 = 19 MB (oko 25 s programa). Ranijih 5000000 je bilo 940 MB po procesu.
             "-i", f"{UDP}?fifo_size=100000&buffer_size=8388608&overrun_nonfatal=1&timeout=30000000",
             # slika se samo prepakuje; zvuk se ponovo kodira uz aresample, da izgubljen UDP paket ne pravi
             # seckanje ni pomeranje zvuka u odnosu na sliku
             "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
             "-af", "aresample=async=1000:first_pts=0", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
             "-f", "flv", url],
            stdout=subprocess.DEVNULL, stderr=open(PODACI / "dogadjaji-relej.log", "ab"))
        self.relej_za = x["src"]
        x.setdefault("relej_od", datetime.now(timezone.utc).isoformat())
        log.info("Događaji: šaljem program na prenos %s", x["bid"])

    def _zatvori_ostale(self, osim: str) -> bool:
        """Prenos koji je ostao uživo na istom ključu zadržava signal, pa novi nikad ne krene: zatvori ga."""
        sid = (self.d.get("strim") or {}).get("id")
        if not sid:
            return False
        zatvoren = False
        j = self._api("GET", "liveBroadcasts", params={"part": "status,contentDetails", "mine": "true",
                                                       "maxResults": 25})
        for b in j.get("items", []):
            if b["id"] != osim and b["contentDetails"].get("boundStreamId") == sid and \
                    b["status"]["lifeCycleStatus"] in ("live", "liveStarting", "testing", "testStarting"):
                try:
                    self._api("POST", "liveBroadcasts/transition", params={"id": b["id"], "broadcastStatus": "complete",
                                                                            "part": "status"})
                    log.info("Događaji: zatvoren zaostali prenos %s", b["id"])
                except Exception as e:
                    log.info("Događaji: zaostali prenos %s: %s", b["id"], e)
                    self.d["zatvori"][b["id"]] = time.time()
                zatvoren = True
        return zatvoren

    def _dovrsi_zatvaranje(self):
        """Ponovo zatvara prenose koje YouTube nije zatvorio. Prenos koji nikad nije bio uživo nema snimak,
        pa ga prebacujemo u privatne (inače ostaje prazan „zakazan” video). Odustajemo posle 2 h."""
        if not self.d["zatvori"]:
            return
        j = self._api("GET", "liveBroadcasts", params={"part": "status", "id": ",".join(list(self.d["zatvori"])[:50])})
        st = {b["id"]: b["status"]["lifeCycleStatus"] for b in j.get("items", [])}
        for bid, t in list(self.d["zatvori"].items()):
            s = st.get(bid)
            try:
                if s in (None, "complete", "revoked"):
                    pass
                elif s in ("live", "liveStarting"):
                    self._api("POST", "liveBroadcasts/transition", params={"id": bid, "broadcastStatus": "complete",
                                                                            "part": "status"})
                    log.info("Događaji: naknadno zatvoren prenos %s", bid)
                elif bid not in {x["bid"] for x in self.d["dog"].values() if not x.get("kraj")}:
                    # sklanjamo ga sa kanala bez brisanja (pravilo: ništa se ne briše bez arhive)
                    self._api("PUT", "videos", params={"part": "status"}, json={"id": bid, "status": {
                        "privacyStatus": "private", "selfDeclaredMadeForKids": False}})
                    log.info("Događaji: prazan prenos %s (%s, nikad nije bio uživo) prebačen u privatne", bid, s)
                else:
                    continue
                del self.d["zatvori"][bid]
            except Exception as e:
                log.info("Događaji zatvaranje %s: %s", bid, e)
                if time.time() - t > 7200:
                    del self.d["zatvori"][bid]

    def _zaustavi_relej(self):
        if self.relej and self.relej.poll() is None:
            self.relej.terminate()
            try:
                self.relej.wait(10)
            except Exception:
                self.relej.kill()
        self.relej, self.relej_za = None, None

    def _zavrsi(self, x: dict):
        self._zaustavi_relej()
        try:
            self._api("POST", "liveBroadcasts/transition", params={"id": x["bid"], "broadcastStatus": "complete",
                                                                    "part": "status"})
        except Exception as e:
            log.info("Događaji kraj (pokušavam ponovo): %s", e)
            self.d["zatvori"][x["bid"]] = time.time()
        x["kraj"] = datetime.now(timezone.utc).isoformat()
        trajalo = (datetime.now(timezone.utc) - _dt(x.get("relej_od") or x["pocetak"])).total_seconds()
        try:
            self._api("PUT", "videos", params={"part": "snippet"}, json={"id": x["bid"], "snippet": {
                "title": self._naslov(x, "SNIMAK"), "description": self._opis(x, snimak=True), "categoryId": "25",
                "defaultLanguage": "sr", "defaultAudioLanguage": "sr"}})
            self._postavi_slicicu(x, "CELA SEDNICA" if trajalo > 3600 else "SNIMAK", self._kadar(x["src"]))
        except Exception as e:
            log.info("Događaji posle kraja: %s", e)
        log.info("Događaji: prenos %s završen, ostaje kao snimak", x["bid"])

    def _zavrsi_ili_obrisi(self, x: dict):
        """Izvor je bio uživo na programu -> ostaje snimak. Inače je na prenosu bila samo naša
        najava/punjenje (izvor kasni, otkazan ili ga je pretekao drugi prenos): takav video ne
        sme da ostane javno pod imenom događaja, pa ga brišemo; ako izvor kasnije krene, zakazuje se novi."""
        if x.get("izvor_uzivo"):
            self._zavrsi(x)
            return
        self._zaustavi_relej()
        try:
            self._api("DELETE", "videos", params={"id": x["bid"]})
            log.info("Događaji: obrisan prenos %s (izvor nije bio uživo, bila je samo najava)", x["bid"])
        except Exception as e:
            log.info("Događaji brisanje prenosa bez izvora: %s", e)
        x["kraj"], x["obrisan"], x["ponovo"] = datetime.now(timezone.utc).isoformat(), True, True

    # ------------------------------------------------------------ krug (poziva ga režija svakih ~20 s)
    def korak(self, najave: list[dict], uzivo: dict | None, dnevni_red=None, gotovi=()):
        if not self.aktivan():
            self._zaustavi_relej()
            return
        sad = datetime.now(timezone.utc)
        try:
            # 1) zakaži jedan novi događaj po krugu (Claude + API traju nekoliko sekundi)
            kandidati = ([uzivo] if uzivo and not str(uzivo["id"]).startswith("rucno-") else []) + [
                n for n in najave if n.get("pocetak") and timedelta(minutes=-30) < n["pocetak"] - sad < UNAPRED]
            for n in kandidati:
                st = self.d["dog"].get(n["id"])
                if st and st.get("ponovo") and uzivo and n["id"] == uzivo["id"]:
                    del self.d["dog"][n["id"]]   # izvor je ipak krenuo posle brisanja: novi prenos
                if n["id"] not in self.d["dog"] and time.time() - self.greska_t > 900:
                    try:
                        self.zakazi(n, dnevni_red(n.get("opis", "")) if dnevni_red else None)
                    except Exception as e:
                        self.greska_t = time.time()
                        log.info("Događaji zakazivanje: %s", e)
                    break

            # 1b) tema nije uspela (Claude nije odgovorio): ponovo, pa novi naslov, opis i sličica
            for x in self.d["dog"].values():
                if not x.get("kraj") and not x["tema"].get("ok") and \
                        time.time() - x.get("tema_t", 0) > 600:
                    x["tema_t"] = time.time()
                    t = self._tema(x)
                    if t.get("ok"):
                        x["tema"] = t
                        poc = _dt(x["pocetak"])
                        self._api("PUT", "videos", params={"part": "snippet"}, json={"id": x["bid"], "snippet": {
                            "title": self._naslov(x), "description": self._opis(x), "categoryId": "25",
                            "defaultLanguage": "sr", "defaultAudioLanguage": "sr"}})
                        if x.get("relej_od"):
                            self._postavi_slicicu(x, "PRENOS" if x.get("snimak") else "UŽIVO", self._kadar(x["src"]))
                        else:
                            self._postavi_slicicu(x, f"UŽIVO {poc.astimezone(TZ):%H:%M}")
                        log.info("Događaji: nova tema za %s: %s", x["bid"], self._naslov(x))
                    break

            # 2) koji događaj je sada na programu
            cilj = None
            if uzivo and uzivo["id"] in self.d["dog"] and not self.d["dog"][uzivo["id"]].get("kraj"):
                cilj = self.d["dog"][uzivo["id"]]
            else:
                for n in najave:
                    x = self.d["dog"].get(n["id"])
                    if x and not x.get("kraj") and n.get("pocetak") and -KASNI < n["pocetak"] - sad < RANIJE:
                        cilj = x
                        break
            if cilj:
                self.bez_izvora = None
                if uzivo and uzivo["id"] == cilj["src"]:
                    cilj["izvor_uzivo"] = True
                if self.relej_za != cilj["src"] or not self.relej or self.relej.poll() is not None:
                    if self.relej_za and self.relej_za != cilj["src"]:
                        self._zavrsi_ili_obrisi(self.d["dog"][self.relej_za])
                    if time.time() - self.greska_t > 120:
                        try:
                            self._pokreni_relej(cilj)
                        except Exception as e:
                            self.greska_t = time.time()
                            log.info("Događaji relej: %s", e)
                elif not cilj.get("kadar") and uzivo and uzivo["id"] == cilj["src"] and cilj.get("relej_od") and \
                        sad - _dt(cilj["relej_od"]) > timedelta(minutes=5):
                    k = self._kadar(cilj["src"])
                    cilj["kadar"] = True
                    if k:
                        self._postavi_slicicu(cilj, "PRENOS" if cilj.get("snimak") else "UŽIVO", k)
            elif self.relej_za:
                self.bez_izvora = self.bez_izvora or time.time()
                # snimak sednice prekida Dnevnik (oko 8 min), pa se posle nastavlja: prenos tada ne zatvaramo
                pauza = POSLE_SNIMAK if self.d["dog"][self.relej_za].get("snimak") and self.relej_za not in gotovi else POSLE
                if time.time() - self.bez_izvora > pauza:
                    self._zavrsi_ili_obrisi(self.d["dog"][self.relej_za])
                    self.bez_izvora = None

            # 2b) prenosi koje YouTube nije zatvorio iz prvog pokušaja
            try:
                self._dovrsi_zatvaranje()
            except Exception as e:
                log.info("Događaji zatvaranje: %s", e)

            # 3) otkazani događaji: zakazan, nikad nije krenuo, prošlo 2 h od početka -> obriši
            for k, x in list(self.d["dog"].items()):
                if not x.get("relej_od") and not x.get("kraj") and sad - _dt(x["pocetak"]) > timedelta(hours=2):
                    try:
                        self._api("DELETE", "liveBroadcasts", params={"id": x["bid"]})
                        log.info("Događaji: obrisan prenos %s koji nije krenuo", x["bid"])
                    except Exception as e:
                        log.info("Događaji brisanje: %s", e)
                    x["kraj"], x["obrisan"] = sad.isoformat(), True
                if x.get("kraj") and sad - _dt(x["kraj"]) > timedelta(days=30):
                    del self.d["dog"][k]
            self._sacuvaj()
        except Exception as e:
            log.info("Događaji: %s", e)
