"""Podaci za bočne module: kursna lista NBS i vreme u Beogradu (javni, besplatni API-ji)."""
from __future__ import annotations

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
    do = re.search(r"važiti do (\d{1,2})\.(\d{1,2})\.\d{4}", t)
    return {"cene": out, "do": f"{int(do.group(1))}.{int(do.group(2))}." if do else ""}


def gorivo() -> dict | None:
    """Cene goriva u Srbiji (menjaju se petkom u 15h). Keš 6 sati, da se izvor ne opterećuje."""
    import json
    import time
    from .config import ROOT
    cf = ROOT / ".og-cache" / "gorivo.json"
    try:
        if cf.exists() and time.time() - cf.stat().st_mtime < 6 * 3600:
            return json.loads(cf.read_text(encoding="utf-8"))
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


FUDBAL_LIGE = (("srb.1", "Superliga"), ("uefa.champions", "Liga šampiona"), ("uefa.europa", "Liga Evrope"),
               ("uefa.europa.conf", "Liga konferencije"), ("eng.1", "Premijer liga"), ("esp.1", "La Liga"),
               ("ita.1", "Serija A"), ("ger.1", "Bundesliga"), ("fra.1", "Liga 1"))
SRB_KLUBOVI = ("Crvena zvezda", "Red Star", "Partizan", "Vojvodina", "TSC", "Čukarički", "Radnički")


def fudbal() -> list[dict]:
    """Današnje utakmice glavnih liga (ESPN, javni podaci). Uživo prvo, pa srpski klubovi, pa po vremenu."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Belgrade")
    dan = datetime.now(tz).strftime("%Y%m%d")
    out = []
    for kod, liga in FUDBAL_LIGE:
        try:
            r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{kod}/scoreboard", params={"dates": dan}, timeout=6)
            for e in r.json().get("events", []):
                c = e["competitions"][0]
                tim = {x["homeAway"]: x for x in c["competitors"]}
                st = e["status"]["type"]
                stanje = "uzivo" if st.get("state") == "in" else ("kraj" if st.get("completed") else "uskoro")
                pocetak = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(tz)
                d, g = tim.get("home", {}), tim.get("away", {})
                out.append({"liga": liga, "kod": kod, "id": e.get("id"), "stanje": stanje,
                            "min": e["status"].get("displayClock", "") if stanje == "uzivo" else "",
                            "sat": pocetak.strftime("%H:%M"),
                            "d": d.get("team", {}).get("shortDisplayName") or d.get("team", {}).get("displayName", ""),
                            "g": g.get("team", {}).get("shortDisplayName") or g.get("team", {}).get("displayName", ""),
                            "dg": d.get("score", ""), "gg": g.get("score", "")})
        except Exception:
            continue
    red = {"uzivo": 0, "uskoro": 1, "kraj": 2}
    out.sort(key=lambda m: (red[m["stanje"]], 0 if any(k in m["d"] + m["g"] for k in SRB_KLUBOVI) or m["kod"] == "srb.1" else 1, m["sat"]))
    return out[:12]
