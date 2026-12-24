#!/usr/bin/env bash
# Postavljanje nove verzije na server (poziva ga tv.yml). Pravilo: prenos uživo se NE prekida.
# Ako je na programu pravi prenos uživo (ili pauza usred njega), odmah se zamenjuju samo objave i videoteka,
# a program (tv) se zamenjuje sam čim se prenos završi (najduže 12 h čekanja, posle toga svakako).
# (prenosi sa sajta Skupštine nemaju "pocetak_prenosa", zato se gleda samo da li je na programu događaj koji nije snimak)
set -uo pipefail
cd /opt/prestonica/tv
uzivo() {
  python3 -c '
import json, sys
try:
    s = json.load(open("/opt/prestonica/tv/podaci/stanje.json"))
except Exception:
    sys.exit(1)
d = s.get("dogadjaj") or {}
sys.exit(0 if s.get("stanje") in ("uzivo", "vesti", "rezime") and d and not d.get("snimak") else 1)'
}
if [ "${1:-}" = "--cekaj" ]; then
  for _ in $(seq 720); do uzivo || break; sleep 60; done
  echo "$(date '+%F %T') prenos završen: menjam program (tv)"
  docker compose up -d tv
  exit 0
fi
docker compose build || exit 1
pkill -f 'postavi_program.sh --cekaj' 2>/dev/null || true
if uzivo; then
  echo "Prenos uživo je na programu: program (tv) se zamenjuje posle kraja prenosa, objave i videoteka odmah."
  docker compose up -d --no-deps objave videoteka
  cp "$0" /opt/prestonica/tv/podaci/postavi_program.sh
  setsid nohup bash /opt/prestonica/tv/podaci/postavi_program.sh --cekaj </dev/null >>/opt/prestonica/tv/podaci/odlozeno-postavljanje.log 2>&1 &
else
  docker compose up -d
fi
docker image prune -f >/dev/null
