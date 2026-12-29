"""Čuvar slike: kad se Chromium-ova stranica programa sruši ("Aw, Snap!") ili zaglavi, restartuje pregledač.

Pregledač proces ostaje živ kad padne samo stranica, pa ga emiter.sh ne bi sam podigao, a na YouTube bi išla
stranica sa greškom. Ovde se preko lokalnog DevTools porta (127.0.0.1:9222) svakih 10 s u stranici programa
izvrši sitan JavaScript. Ako tri provere zaredom ne uspeju (stranica srušena, zaglavljena ili prikazuje grešku),
ubija se pregledač, a emiter.sh ga ponovo pokreće za ~3 s. Najviše jednom u 2 min.

Stranica programa vremenom troši sve više memorije (29.12.2026: 0,4 GB posle pokretanja, 2,5 GB posle 20 h), a kad
server ostane bez memorije, sistem gasi delove programa. Zato se pregledač restartuje i kad pređe MEKO_MB, ali samo
dok je na programu obična petlja vesti; usred prenosa uživo ili Dnevnika tek iznad TVRDO_MB.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("cuvar_slike")

CDP = "http://127.0.0.1:9222"
PERIOD = 10        # s između provera
PRAG = 3           # neuspelih provera zaredom pre restarta
PAUZA = 120        # s najmanje između dva restarta
POCETAK = 40       # s čekanja posle pokretanja/restarta, dok se program ne učita
MEKO_MB = 2000     # iznad ovoga restart kad je na programu petlja
TVRDO_MB = 4000    # iznad ovoga restart uvek: kratak prekid slike je bolji od gašenja celog programa
STANJE = Path(os.environ.get("PODACI", "/data")) / "stanje.json"


def memorija_mb(proc: Path = Path("/proc")) -> int:
    """Najveća stranica pregledača (proces „renderer“), stvarna memorija u MB; 0 ako se ne može pročitati."""
    najvise = 0
    for d in proc.glob("[0-9]*"):
        try:
            if b"--type=renderer" not in (d / "cmdline").read_bytes():
                continue
            for red in (d / "status").read_text().splitlines():
                if red.startswith("VmRSS:"):
                    najvise = max(najvise, int(red.split()[1]) // 1024)
        except (OSError, ValueError, IndexError):   # proces se u međuvremenu ugasio
            continue
    return najvise


def stanje_programa() -> str:
    try:
        return str(json.loads(STANJE.read_text()).get("stanje") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def previse_memorije(mb: int, stanje: str) -> bool:
    return mb > TVRDO_MB or (mb > MEKO_MB and stanje == "petlja")


def provera(pw) -> bool:
    """True ako stranica programa (127.0.0.1:8090) odgovara na JavaScript."""
    browser = pw.chromium.connect_over_cdp(CDP, timeout=8000)
    try:
        for ctx in browser.contexts:
            for page in ctx.pages:
                if "127.0.0.1:8090" not in page.url:
                    continue
                page.set_default_timeout(5000)
                return page.evaluate("() => document.readyState") in ("interactive", "complete")
        return False  # nema stranice programa (npr. chrome-error://)
    finally:
        browser.close()  # prekida samo vezu, pregledač radi dalje


def main() -> None:
    time.sleep(POCETAK)
    lose, poslednji = 0, 0.0
    with sync_playwright() as pw:
        while True:
            try:
                ok = provera(pw)
            except Exception as e:  # srušena stranica, port ne odgovara, istek vremena
                log.info("Čuvar slike: provera nije uspela: %s", str(e).splitlines()[0][:160])
                ok = False
            lose = 0 if ok else lose + 1
            if lose >= PRAG and time.time() - poslednji > PAUZA:
                log.warning("Čuvar slike: stranica programa ne odgovara %d puta zaredom, restartujem pregledač", lose)
                subprocess.run(["pkill", "-f", "--", "--kiosk"], timeout=10)
                poslednji, lose = time.time(), 0
                time.sleep(POCETAK)
                continue
            mb = memorija_mb()
            if mb > MEKO_MB and time.time() - poslednji > PAUZA:
                stanje = stanje_programa()
                if previse_memorije(mb, stanje):
                    log.warning("Čuvar slike: stranica programa troši %d MB (stanje: %s), restartujem pregledač", mb, stanje)
                    subprocess.run(["pkill", "-f", "--", "--kiosk"], timeout=10)
                    poslednji, lose = time.time(), 0
                    time.sleep(POCETAK)
                    continue
            time.sleep(PERIOD)


if __name__ == "__main__":
    main()
