FROM debian:13-slim

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ffmpeg firefox-esr python3 tini \
        fonts-dejavu-core fonts-noto-core fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home worker \
    && install --directory --owner=worker --group=worker /data

COPY LICENSE server.py render.py slides.py /app/

USER worker
ENV PYTHONDONTWRITEBYTECODE=1 VIDEOWORKER_HOST=0.0.0.0 VIDEOWORKER_DATA=/data
VOLUME /data
EXPOSE 8090
ENTRYPOINT ["tini", "--", "python3", "/app/server.py"]
