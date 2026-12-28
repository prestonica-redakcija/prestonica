"""Podaci za bočne module: kursna lista NBS i vreme u Beogradu (javni, besplatni API-ji)."""
from __future__ import annotations

import re

import requests

WMO = {0: "Vedro", 1: "Pretežno vedro", 2: "Delimično oblačno", 3: "Oblačno", 45: "Magla", 48: "Magla", 51: "Rosulja", 53: "Rosulja",
       55: "Rosulja", 61: "Slaba kiša", 63: "Kiša", 65: "Jaka kiša", 71: "Slab sneg", 73: "Sneg", 75: "Jak sneg", 80: "Pljuskovi",
       81: "Pljuskovi", 82: "Jaki pljuskovi", 95: "Grmljavina"}


def kurs() -> list[dict]:
    out = []
    for code in ("eur", "usd", "chf"):
        try:
            r = requests.get(f"https://kurs.resenje.org/api/v1/currencies/{code}/rates/today", timeout=8)
            j = r.json()
            out.append({"code": code.upper(), "rate": float(j["exchange_middle"]), "date": j.get("date", "")})
        except Exception:
            pass
    return out


def _vreme_om() -> dict | None:
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast",
                         params={"latitude": 44.82, "longitude": 20.46, "current": "temperature_2m,weather_code",
                                 "daily": "temperature_2m_max,temperature_2m_min", "timezone": "Europe/Belgrade", "forecast_days": 1},
                         timeout=8)
        j = r.json()
        return {"temp": round(j["current"]["temperature_2m"]), "opis": WMO.get(j["current"]["weather_code"], ""),
                "max": round(j["daily"]["temperature_2m_max"][0]), "min": round(j["daily"]["temperature_2m_min"][0])}
    except Exception:
        return None


GORIVO_URL = "https://nafta.hr/sr/cene-goriva-srbija/"
GORIVA = (("Evrodizel", "Eurodizel"), ("BMB 95", "BMB 95 Benzin"), ("Autoplin", "Autoplin (Tečni Naftni Gas)"))


def _gorivo_parse(page: str) -> dict | None:
    import html as _h
    import re
    from collections import Counter
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", t)))
    heads = list(re.finditer(r"(Eurodizel Premium|Eurodizel|BMB 95 Premium Benzin|BMB 95 Benzin|BMB 100 Benzin|Autoplin \(Tečni Naftni Gas\)) Kompanija EUR DIN", t))
    out = []
    for naziv, kljuc in GORIVA:
        for i, m in enumerate(heads):
            if m.group(1) != kljuc:
                continue
            kraj = heads[i + 1].start() if i + 1 < len(heads) else m.end() + 700
            cene = [float(x.replace(",", ".")) for x in re.findall(r"(\d{2,3},\d\d) RSD", t[m.end():kraj])]
            if cene:
                najcesca = Counter(cene).most_common(1)[0][0]
                out.append({"naziv": naziv, "cena": round(najcesca), "min": round(min(cene))})
            break
    if len(out) < 2:
        return None
    do = re.search(r"važiti do (\d{1,2})\.(\d{1,2})\.(\d{4})", t)
    if not do:
        return {"cene": out, "do": "", "do_iso": ""}
    d, m, g = (int(x) for x in do.groups())
    return {"cene": out, "do": f"{d}.{m}.", "do_iso": f"{g:04d}-{m:02d}-{d:02d}"}


def _gorivo_sat(dan: str):
    """Trenutak smene cenovnika: tog dana u 15h po Beogradu. None ako datum ne valja."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        return datetime.strptime(str(dan), "%Y-%m-%d").replace(hour=15, tzinfo=ZoneInfo("Europe/Belgrade"))
    except ValueError:
        return None


def _gorivo_upis(u: dict) -> dict:
    """Ručno upisana cena iz config/gorivo.yaml u istom obliku kao sa izvora. ValueError ako upis ne valja."""
    if not isinstance(u, dict):
        raise ValueError("fajl mora da ima polja od, do, izvor i cene")
    od, do = _gorivo_sat(u.get("od")), _gorivo_sat(u.get("do"))
    if not od or not do or not od < do:
        raise ValueError("polja od i do moraju biti datumi GGGG-MM-DD, od pre do")
    if not str(u.get("izvor") or "").startswith("https://"):
        raise ValueError("polje izvor mora biti link (https://)")
    cene = u.get("cene")
    nazivi = [n for n, _ in GORIVA]
    if not isinstance(cene, dict) or not {"Evrodizel", "BMB 95"} <= set(cene) <= set(nazivi):
        raise ValueError(f"cene moraju imati Evrodizel i BMB 95; dozvoljeni nazivi: {', '.join(nazivi)}")
    out = []
    for n in nazivi:
        if n not in cene:
            continue
        c = cene[n]
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not 50 <= c <= 500:
            raise ValueError(f"{n}: cena mora biti broj u dinarima, od 50 do 500")
        out.append({"naziv": n, "cena": round(c), "min": round(c)})
    return {"cene": out, "do": f"{do.day}.{do.month}.", "do_iso": do.date().isoformat(), "od_iso": od.date().isoformat()}


def _gorivo_izbor(izvor: dict | None, upis: dict | None, sada) -> dict | None:
    """Ručni upis važi od svog početka dok izvor ne objavi istu cenu ili cenu za noviji period (P17, Daniel 28.12.2026).
    Isti period sa drugom cenom: važi upis (npr. promena akcize usred nedelje).
    Gorivo koje nije upisano (najčešće autoplin) ostaje sa izvora."""
    izbor = izvor
    if upis and sada >= _gorivo_sat(upis["od_iso"]):
        upisane = {c["naziv"]: c for c in upis["cene"]}
        sa_izvora = {c["naziv"]: c for c in (izvor or {}).get("cene", [])}
        iste = all(n in sa_izvora and sa_izvora[n]["cena"] == c["cena"] for n, c in upisane.items())
        do = (izvor or {}).get("do_iso", "")
        if do > upis["do_iso"] or (do == upis["do_iso"] and iste):
            upis = None
    else:
        upis = None
    if upis:
        cene = [upisane.get(n) or sa_izvora.get(n) for n, _ in GORIVA]
        izbor = {"cene": [c for c in cene if c], "do": upis["do"], "do_iso": upis["do_iso"]}
    if not izbor:
        return None
    kraj = _gorivo_sat(izbor.get("do_iso", ""))
    return {**izbor, "isteklo": bool(kraj and sada >= kraj)}


def gorivo() -> dict | None:
    """Cene goriva u Srbiji (menjaju se petkom u 15h): izvor, ili ručni upis iz config/gorivo.yaml kad izvor kasni."""
    from datetime import datetime, timezone
    from .config import _yaml
    upis = None
    try:
        upis = _gorivo_upis(_yaml("gorivo.yaml"))
    except Exception as e:                      # loš upis ne sme da zaustavi portal
        print(f"  ! config/gorivo.yaml preskočen: {e}")
    return _gorivo_izbor(_gorivo_izvor(), upis, datetime.now(timezone.utc))


def _gorivo_izvor() -> dict | None:
    """Cene sa nafta.hr. Keš 6 sati, da se izvor ne opterećuje; kad cenovnik istekne, pola sata, da se nova cena brzo uhvati."""
    import json
    import time
    from .config import ROOT
    cf = ROOT / ".og-cache" / "gorivo.json"
    try:
        if cf.exists():
            d = json.loads(cf.read_text(encoding="utf-8"))
            kraj = _gorivo_sat(d.get("do_iso", ""))
            vazi = bool(kraj and time.time() < kraj.timestamp())
            if time.time() - cf.stat().st_mtime < (6 * 3600 if vazi else 1800):
                return d
    except Exception:
        pass
    try:
        r = requests.get(GORIVO_URL, timeout=12, headers={"User-Agent": "Mozilla/5.0 (compatible; PrestonicaBot/1.0; +https://prestonica.rs)"})
        r.raise_for_status()
        d = _gorivo_parse(r.text)
        if d:
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            return d
    except Exception:
        pass
    try:
        return json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else None
    except Exception:
        return None


def _met_kod(sym: str) -> int:
    s = (sym or "").split("_")[0]
    for k, v in (("thunder", 95), ("snow", 73), ("sleet", 61), ("showers", 80), ("heavyrain", 65), ("lightrain", 61), ("rain", 63), ("fog", 45)):
        if k in s:
            return v
    return {"partlycloudy": 2, "fair": 1, "clearsky": 0}.get(s, 3)


def _vreme_met() -> dict | None:
    """Rezervni izvor (met.no) kad je open-meteo nedostupan ili ograničen."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        r = requests.get("https://api.met.no/weatherapi/locationforecast/2.0/compact", params={"lat": 44.82, "lon": 20.46},
                         headers={"User-Agent": "PrestonicaBot/1.0 (+https://prestonica.rs; redakcija@prestonica.rs)"}, timeout=10)
        ts = r.json()["properties"]["timeseries"]
        c = ts[0]["data"]
        temp = c["instant"]["details"]["air_temperature"]
        sym = ((c.get("next_1_hours") or c.get("next_6_hours") or {}).get("summary") or {}).get("symbol_code", "")
        tz = ZoneInfo("Europe/Belgrade")
        dan = datetime.now(tz).date()
        t = [x["data"]["instant"]["details"]["air_temperature"] for x in ts
             if datetime.fromisoformat(x["time"].replace("Z", "+00:00")).astimezone(tz).date() == dan] or [temp]
        return {"temp": round(temp), "opis": WMO.get(_met_kod(sym), ""), "max": round(max(t)), "min": round(min(t))}
    except Exception:
        return None


def vreme() -> dict | None:
    return _vreme_om() or _vreme_met()


# ---------------------------------------------------------------------------
# Berze, kripto i fudbal za bocna polja na sirokom ekranu (Daniel, 5.12.2026)
# ---------------------------------------------------------------------------
TRZISTA = (
    ("sad", "S&P 500", "^GSPC"), ("sad", "Nasdaq", "^IXIC"), ("sad", "Nvidia", "NVDA"), ("sad", "Apple", "AAPL"),
    ("sad", "Microsoft", "MSFT"), ("sad", "Alphabet", "GOOGL"), ("sad", "Amazon", "AMZN"), ("sad", "Meta", "META"),
    ("sad", "Tesla", "TSLA"), ("sad", "Broadcom", "AVGO"), ("sad", "Palantir", "PLTR"), ("sad", "AMD", "AMD"),
    ("eu", "Euro Stoxx 50", "^STOXX50E"), ("eu", "DAX", "^GDAXI"), ("eu", "ASML", "ASML.AS"), ("eu", "SAP", "SAP.DE"),
    ("eu", "LVMH", "MC.PA"), ("eu", "Siemens", "SIE.DE"), ("eu", "Novo Nordisk", "NOVO-B.CO"), ("eu", "Airbus", "AIR.PA"),
    ("kr", "Bitcoin", "BTC-USD"), ("kr", "Ethereum", "ETH-USD"), ("kr", "Solana", "SOL-USD"), ("kr", "Zlato", "GC=F"),
    ("kr", "Nafta Brent", "BZ=F"),
)
VALUTA = {"USD": "$", "EUR": "€", "DKK": "kr"}


def _yahoo(sym: str) -> dict | None:
    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}",
                         params={"range": "1d", "interval": "1d"}, timeout=8,
                         headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"})
        m = r.json()["chart"]["result"][0]["meta"]
        p, pc = float(m["regularMarketPrice"]), float(m.get("chartPreviousClose") or m.get("previousClose") or 0)
        return {"cena": p, "promena": round((p - pc) / pc * 100, 2) if pc else 0.0, "valuta": m.get("currency", "USD")}
    except Exception:
        return None


def trzista() -> list[dict]:
    """Cene sa berzi (kasne do 15 min). Keš 10 min; ako izvor ne radi, poslednje poznato stanje."""
    import json
    import time
    from concurrent.futures import ThreadPoolExecutor
    from .config import ROOT
    cf = ROOT / ".og-cache" / "trzista.json"
    try:
        if cf.exists() and time.time() - cf.stat().st_mtime < 600:
            return json.loads(cf.read_text(encoding="utf-8"))
    except Exception:
        pass
    with ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(lambda t: _yahoo(t[2]), TRZISTA))
    out = []
    for (grupa, ime, sym), d in zip(TRZISTA, res):
        if d:
            out.append({"grupa": grupa, "ime": ime, "sym": sym, "cena": d["cena"], "promena": d["promena"],
                        "znak": VALUTA.get(d["valuta"], "" if sym.startswith("^") else d["valuta"] + " ")})
    if len(out) >= 6:
        try:
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        return out
    try:
        return json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else []
    except Exception:
        return []


# Fudbal danas po ligama, sa grbovima (Daniel 9.12.2026): grupe po ligi, grb u krugu, klik otvara ligu
FUDBAL_LIGE = (("srb.1", "Superliga", "Srbija", "SL"), ("uefa.champions", "Liga šampiona", "UEFA", "LŠ"),
               ("uefa.europa", "Liga Evrope", "UEFA", "LE"), ("uefa.europa.conf", "Liga konferencije", "UEFA", "LK"),
               ("eng.1", "Premijer liga", "Engleska", "PL"), ("esp.1", "La Liga", "Španija", "LL"),
               ("ita.1", "Serija A", "Italija", "SA"), ("ger.1", "Bundesliga", "Nemačka", "BL"),
               ("fra.1", "Liga 1", "Francuska", "L1"))
SRB_KLUBOVI = ("Crvena zvezda", "Red Star", "Partizan", "Vojvodina", "TSC", "Čukarički", "Radnički")


def _tim(x: dict) -> dict:
    t = x.get("team", {}) or {}
    boja = (t.get("color") or "").strip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", boja) or boja.lower() in ("ffffff", "000000"):
        boja = "1f3a6b"
    ime = t.get("shortDisplayName") or t.get("displayName", "")
    logo = t.get("logo") or ""
    return {"ime": ime, "ab": (t.get("abbreviation") or ime[:3]).upper()[:3], "boja": boja,
            "logo": logo if logo.startswith("https://") else "", "gol": x.get("score", ""), "pob": bool(x.get("winner"))}


def fudbal() -> list[dict]:
    """Današnje utakmice glavnih liga (ESPN, javni podaci), grupisane po ligi.
    Svaka grupa: liga, zemlja, grb lige, broj utakmica i uživo; u grupi uživo prvo, pa po vremenu, pa završene."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Belgrade")
    dan = datetime.now(tz).strftime("%Y%m%d")
    red = {"uzivo": 0, "uskoro": 1, "kraj": 2}
    grupe = []
    for kod, liga, zemlja, kratko in FUDBAL_LIGE:
        try:
            r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{kod}/scoreboard", params={"dates": dan}, timeout=6)
            j = r.json()
        except Exception:
            continue
        logo = ""
        try:
            logo = (j.get("leagues") or [{}])[0].get("logos", [{}])[0].get("href", "") or ""
        except Exception:
            pass
        mecevi = []
        for e in j.get("events", []):
            try:
                c = e["competitions"][0]
                tim = {x["homeAway"]: x for x in c["competitors"]}
                st = e["status"]["type"]
                stanje = "uzivo" if st.get("state") == "in" else ("kraj" if st.get("completed") else "uskoro")
                if st.get("name") in ("STATUS_POSTPONED", "STATUS_CANCELED"):
                    stanje = "odlozeno"
                pocetak = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(tz)
                mecevi.append({"kod": kod, "id": e.get("id"), "stanje": stanje,
                               "min": e["status"].get("displayClock", "") if stanje == "uzivo" else "",
                               "sat": pocetak.strftime("%H:%M"),
                               "d": _tim(tim.get("home", {})), "g": _tim(tim.get("away", {}))})
            except Exception:
                continue
        if not mecevi:
            continue
        mecevi.sort(key=lambda m: (red.get(m["stanje"], 3), m["sat"]))
        srb = kod == "srb.1" or any(k in m["d"]["ime"] + m["g"]["ime"] for m in mecevi for k in SRB_KLUBOVI)
        grupe.append({"kod": kod, "liga": liga, "zemlja": zemlja, "kratko": kratko,
                      "logo": logo if logo.startswith("https://") else "", "mecevi": mecevi[:12], "n": len(mecevi),
                      "uzivo": sum(m["stanje"] == "uzivo" for m in mecevi),
                      "uskoro": sum(m["stanje"] == "uskoro" for m in mecevi), "srb": srb})
    # otvorena na ucitavanju: liga sa utakmicom uzivo, pa srpska, pa prva koja tek igra, pa prva
    cilj = (next((g for g in grupe if g["uzivo"]), None) or next((g for g in grupe if g["srb"] and g["uskoro"]), None)
            or next((g for g in grupe if g["uskoro"]), None) or (grupe[0] if grupe else None))
    for g in grupe:
        g["otvori"] = g is cilj
    return grupe


if __name__ == "__main__":
    # Provera ručnog upisa pre slanja: python -m engine.widgets
    from .config import _yaml as _y
    print("Upis je ispravan:", _gorivo_upis(_y("gorivo.yaml")))
