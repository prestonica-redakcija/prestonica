# Prestonica TV: ceo kanal u jednom kontejneru (režija, program, emiter).
FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      chromium xvfb pulseaudio pulseaudio-utils ffmpeg python3 python3-requests python3-pip \
      fonts-noto-core fonts-dejavu-core ca-certificates tzdata curl \
 && pip3 install --break-system-packages --no-cache-dir yt-dlp \
 && rm -rf /var/lib/apt/lists/*
ENV TZ=Europe/Belgrade PODACI=/data
WORKDIR /tv
COPY . /tv
VOLUME /data
CMD ["/tv/emiter.sh"]
