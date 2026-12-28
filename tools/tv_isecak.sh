#!/usr/bin/env bash
# Isečak, zvuk ili prepis preko Prestonica TV servera (kad YouTube blokira preuzimanje iz oblaka).
#   tools/tv_isecak.sh spisak
#   tools/tv_isecak.sh prepis <youtube_id>                         (poslednjih 300 redova)
#   tools/tv_isecak.sh reci <id>                                    (ceo prepis, reč po reč: reci-<id>.jsonl)
#   tools/tv_isecak.sh isecak <youtube_id|link> <od> <do>      (do 10 min; 1234, 20:34 ili 1:02:03)
#   tools/tv_isecak.sh zvuk <youtube_id|link> [od] [do]        (m4a 16 kHz mono, do 4 h)
# Fajlovi stižu u ${IZLAZ:-./tv-isecak}/, opis u rezultat.json. Treba `gh` sa pravom na actions.
# Za snimak koji je server već snimio (spisak), vreme je od početka snimanja i seče se bez YouTube-a.
set -euo pipefail
REPO=${REPO:-prestonica-redakcija/prestonica}
RADNJA=${1:?radnja}; IZVOR=${2:-}; OD=${3:-}; DO=${4:-}
OZNAKA="r$(date +%s)$RANDOM"
IZLAZ=${IZLAZ:-./tv-isecak}
mkdir -p "$IZLAZ"
gh api -X POST "repos/$REPO/actions/workflows/tv-isecak.yml/dispatches" -f "ref=${GRANA:-main}" \
  -f "inputs[radnja]=$RADNJA" -f "inputs[izvor]=$IZVOR" -f "inputs[od]=$OD" -f "inputs[do]=$DO" -f "inputs[oznaka]=$OZNAKA" >/dev/null
RUN=""
for _ in $(seq 1 30); do
  sleep 4
  RUN=$(gh api "repos/$REPO/actions/workflows/tv-isecak.yml/runs?per_page=20&event=workflow_dispatch" \
        --jq ".workflow_runs[] | select(.display_title | contains(\"$OZNAKA\")) | .id" | head -1)
  [ -n "$RUN" ] && break
done
[ -n "$RUN" ] || { echo "run nije pronađen" >&2; exit 1; }
echo "run https://github.com/$REPO/actions/runs/$RUN" >&2
for _ in $(seq 1 270); do
  read -r ST ZAK < <(gh api "repos/$REPO/actions/runs/$RUN" --jq '"\(.status) \(.conclusion)"')
  [ "$ST" = completed ] && break
  sleep 10
done
ART=$(gh api "repos/$REPO/actions/runs/$RUN/artifacts" --jq '.artifacts[0].id // empty')
if [ -n "$ART" ]; then
  gh api "repos/$REPO/actions/artifacts/$ART/zip" > "$IZLAZ/a.zip"
  (cd "$IZLAZ" && unzip -oq a.zip && rm a.zip)
fi
cat "$IZLAZ/rezultat.json" 2>/dev/null || true
[ "${ZAK:-}" = success ]
