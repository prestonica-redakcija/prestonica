#!/usr/bin/env bash
# Jednom, na novom serveru (Debian/Ubuntu), kao root:
#   curl -fsSL https://raw.githubusercontent.com/prestonica-redakcija/prestonica/main/tv/postavi.sh | bash
# Posle toga popuniti /opt/prestonica/tv/.env i pokrenuti: cd /opt/prestonica/tv && docker compose up -d --build
set -euo pipefail
apt-get update && apt-get install -y git docker.io docker-compose-v2 || apt-get install -y git docker.io docker-compose-plugin
systemctl enable --now docker
if [ -d /opt/prestonica ]; then git -C /opt/prestonica pull --ff-only; else git clone --depth 1 https://github.com/prestonica-redakcija/prestonica /opt/prestonica; fi
cd /opt/prestonica/tv
[ -f .env ] || cp .env.primer .env
echo "Gotovo. Upiši ključeve u /opt/prestonica/tv/.env, pa: cd /opt/prestonica/tv && docker compose up -d --build"
