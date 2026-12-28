#!/usr/bin/env bash
# Prestonica TV emiter: režija + Chromium (program 1920x1080 na virtuelnom ekranu) + ffmpeg ka YouTube-u.
# Svaki deo se sam podiže ako padne. Ključ za strim: YOUTUBE_STREAM_KEY.
set -u
: "${YOUTUBE_STREAM_KEY:?Nema YOUTUBE_STREAM_KEY}"
RTMP="${RTMP_URL:-rtmp://a.rtmp.youtube.com/live2}/${YOUTUBE_STREAM_KEY}"
BITRATE="${BITRATE:-6000k}"
export DISPLAY=:99
cd "$(dirname "$0")"

uvek() { while true; do "$@"; echo "[emiter] $1 je stao ($?), ponovo za 3 s" >&2; sleep 3; done; }

# zvuk: virtuelna zvučna kartica u koju Chromium svira, a ffmpeg je snima
pulseaudio -D --exit-idle-time=-1 --system=false 2>/dev/null || true
sleep 1
pactl load-module module-null-sink sink_name=tv rate=48000 channels=2 sink_properties=device.description=tv >/dev/null 2>&1 || true
pactl set-default-sink tv >/dev/null 2>&1 || true

uvek Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp &
sleep 2
uvek python3 rezija.py &
sleep 3

PROFIL=$(mktemp -d)
uvek chromium --kiosk --no-first-run --no-default-browser-check --disable-infobars --noerrdialogs \
  --autoplay-policy=no-user-gesture-required --window-position=0,0 --window-size=1920,1080 \
  --user-data-dir="$PROFIL" --disable-features=Translate,MediaRouter --disable-session-crashed-bubble \
  --no-sandbox --disable-dev-shm-usage --force-device-scale-factor=1 \
  --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 http://127.0.0.1:8090/ &
sleep 8

# čuvar slike: ako stranica programa padne ("Aw, Snap!") ili se zaglavi, restartuje pregledač
uvek python3 cuvar_slike.py &

# slika + zvuk -> YouTube. Ključni kadar na 2 s (YouTube preporuka), 30 fps.
# Isti kodirani signal ide i na udp://127.0.0.1:5000: odatle ga dogadjaji.py prosleđuje na prenos događaja
# (bez ponovnog kodiranja), a na udp://127.0.0.1:5001 za prenos na X (x_prenos.py). Ako niko ne sluša, UDP paketi se samo bacaju; 24/7 prenos to ne oseti.
# Red čekanja slike je u sirovim kadrovima od ~8 MB: 32 = najviše ~265 MB. Sa 1024 je pri zagušenju procesora rastao
# preko 2 GB, pa je sistem gasio Xvfb, pregledač i ovaj ffmpeg (28.12.2026).
uvek ffmpeg -nostdin -loglevel warning \
  -thread_queue_size 32 -f x11grab -draw_mouse 0 -video_size 1920x1080 -framerate 30 -i :99.0 \
  -thread_queue_size 1024 -f pulse -i tv.monitor \
  -map 0:v -map 1:a -af "alimiter=limit=0.94:level=disabled" \
  -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p -b:v "$BITRATE" -maxrate "$BITRATE" -bufsize 12000k \
  -g 60 -keyint_min 60 -sc_threshold 0 -c:a aac -b:a 160k -ar 48000 -ac 2 -flags +global_header \
  -f tee "[f=flv:onfail=abort]$RTMP|[f=mpegts:onfail=ignore:bsfs/v=h264_mp4toannexb]udp://127.0.0.1:5000?pkt_size=1316|[f=mpegts:onfail=ignore:bsfs/v=h264_mp4toannexb]udp://127.0.0.1:5001?pkt_size=1316"
