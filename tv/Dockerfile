# Prestonica TV: ceo kanal u jednom kontejneru (režija, program, emiter).
# playwright (bez sopstvenog browsera, koristi sistemski chromium): YouTube objave, tv/objave/.
# opencv (YuNet, modeli/yunet.onnx): lica na slikama, da TV nikad ne seče glavu (fokus.py).
# faster-whisper: prepis sednica za videoteku kad nema titla (tv/videoteka.py), model se skida u /data/modeli.
# deno: yt-dlp ga koristi da reši YouTube JS izazov; bez njega nema formata snimka.
FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      chromium xvfb pulseaudio pulseaudio-utils ffmpeg python3 python3-requests python3-numpy python3-yaml python3-pip python3-pil libatomic1 \
      fonts-noto-core fonts-dejavu-core ca-certificates tzdata curl unzip \
 && pip3 install --break-system-packages --no-cache-dir "yt-dlp[default]" playwright "opencv-python-headless<4.12" faster-whisper \
 && curl -fsSL -o /tmp/deno.zip https://github.com/denoland/deno/releases/latest/download/deno-x86_64-unknown-linux-gnu.zip \
 && unzip -q /tmp/deno.zip -d /usr/local/bin && rm /tmp/deno.zip && deno --version \
 && rm -rf /var/lib/apt/lists/*
ENV TZ=Europe/Belgrade PODACI=/data
WORKDIR /tv
COPY . /tv
VOLUME /data
CMD ["/tv/emiter.sh"]
