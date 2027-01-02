# ---- frontend build ----
FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- ffmpeg: only what music needs (decode the library's formats, encode MP3, change volume; the
# null muxer with pcm_s16le decodes a damaged MP3 to measure it: scanner._read_damaged; mpegts for
# radio HLS segments: radio.py), and one frame of a music video on the NAS as a JPEG thumbnail
# (video_thumbs.py: H.264/HEVC/VP8/VP9/MPEG-4 in mp4/mov/mkv/webm/avi, scaled down); a video's
# sound browsers don't play (AC-3, E-AC-3, DTS, TrueHD, MP2) made AAC, the picture copied (transcode.py). Built with its
# assembly (nasm): without it, swscale's fast paths drew pink stripes and decoding is slower ----
# Debian's ffmpeg package would add about 600 MB; this static build is a few MB.
FROM python:3.12-slim AS ffmpeg
ARG FFMPEG_VERSION=7.1.6
# from ffmpeg.org, release signature checked (key FCF986EA15E6E293A5644F10B4322F04D67658D8)
ARG FFMPEG_SHA256=d1406dea139dba8b99409d78222272fe25fe30cc5dad7e11c70874f45e4ed17f
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential ca-certificates curl xz-utils libmp3lame-dev nasm \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN curl -fsSL "https://ffmpeg.org/releases/ffmpeg-${FFMPEG_VERSION}.tar.xz" -o ffmpeg.tar.xz \
 && echo "${FFMPEG_SHA256}  ffmpeg.tar.xz" | sha256sum -c - \
 && tar xf ffmpeg.tar.xz --strip-components=1
RUN ./configure --disable-everything --disable-autodetect --disable-doc --disable-debug --disable-network \
      --disable-ffplay --disable-ffprobe --disable-avdevice \
      --enable-static --disable-shared --extra-ldexeflags=-static \
      --enable-libmp3lame --enable-encoder=libmp3lame,pcm_s16le,mjpeg,aac --enable-muxer=mp3,null,image2,ipod,mp4,pcm_s16le \
      --enable-bsf=aac_adtstoasc \
      --enable-protocol=file,pipe \
      --enable-demuxer=mp3,flac,mov,aac,ogg,wav,asf,ape,aiff,mpegts,matroska,avi \
      --enable-parser=mpegaudio,flac,aac,vorbis,opus,h264,hevc,vp8,vp9,mpeg4video,mpegvideo,ac3,dca,mlp \
      --enable-decoder=mp3,mp3float,flac,aac,alac,vorbis,opus,wmav1,wmav2,wmapro,wmalossless,ape,pcm_s16le,pcm_s24le,pcm_s32le,pcm_f32le,pcm_f64le,pcm_u8,pcm_s16be,pcm_s24be,pcm_s32be,pcm_f32be,ac3,eac3,dca,truehd,mlp,mp2,mp2float,h264,hevc,vp8,vp9,mpeg4,mpeg1video,mpeg2video \
      --enable-filter=aresample,aformat,anull,volume,null,scale,format \
 && make -j"$(nproc)" ffmpeg && strip ffmpeg && ./ffmpeg -hide_banner -encoders | grep -q libmp3lame \
 && ./ffmpeg -hide_banner -encoders | grep -q pcm_s16le && ./ffmpeg -hide_banner -muxers | grep -q ' null ' \
 && ./ffmpeg -hide_banner -encoders | grep -q mjpeg && ./ffmpeg -hide_banner -decoders | grep -q ' hevc ' \
 && ./ffmpeg -hide_banner -encoders | grep -q ' aac ' && ./ffmpeg -hide_banner -muxers | grep -q ' ipod ' \
 && ./ffmpeg -hide_banner -decoders | grep -q ' eac3 '

# the levels of a song's notes over time, for the bars that move with the music (spectrum.py)
COPY tools/spectrum.c /src/muz/spectrum.c
RUN gcc -O2 -static -o /src/muz-spectrum /src/muz/spectrum.c -lm

# ---- deno: the JavaScript runtime yt-dlp needs for YouTube (extract.py), checked against its release sum ----
FROM python:3.12-slim AS deno
ARG DENO_VERSION=2.9.10
# per architecture (amd64 / arm64: the platform being built, TARGETARCH set by BuildKit; no default here,
# or it would override BuildKit's)
ARG TARGETARCH
ARG DENO_SHA256_AMD64=8ce63c0f2940d01c56d01c24669876398f2308ace98791f0648e882e09cb2b63
ARG DENO_SHA256_ARM64=1bd35139f9c0834e9b79d251584109cbe645954262f6378de313dae527d98e2c
RUN python -c "import hashlib, io, os, urllib.request, zipfile; \
arch, want = {'amd64': ('x86_64', '${DENO_SHA256_AMD64}'), 'arm64': ('aarch64', '${DENO_SHA256_ARM64}')}['${TARGETARCH}' or 'amd64']; \
data = urllib.request.urlopen(f'https://github.com/denoland/deno/releases/download/v${DENO_VERSION}/deno-{arch}-unknown-linux-gnu.zip').read(); \
assert hashlib.sha256(data).hexdigest() == want, 'deno checksum'; \
zipfile.ZipFile(io.BytesIO(data)).extract('deno', '/out'); os.chmod('/out/deno', 0o755)" \
 && /out/deno --version

# ---- runtime ----
FROM python:3.12-slim
ARG APP_VERSION=dev
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_VERSION=${APP_VERSION} \
    MUSIC_DIR=/library/music \
    AUDIOBOOK_DIR=/library/audiobook \
    VIDEO_DIR=/library/video \
    DATA_DIR=/data \
    CONF_DIR=/conf \
    STATIC_DIR=/app/static
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist ./static
COPY --from=ffmpeg /src/ffmpeg /src/muz-spectrum /usr/local/bin/
COPY --from=deno /out/deno /usr/local/bin/deno
# the licenses that come with the image (GPL-3.0-or-later; FFmpeg's LGPL build and the rest: the notices)
COPY LICENSE THIRD_PARTY_NOTICES.md /usr/share/doc/muzplayer/
RUN mkdir -p /data /conf && command -v setpriv
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1
ENTRYPOINT ["/app/entrypoint.sh"]
