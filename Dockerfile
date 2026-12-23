FROM debian:13-slim

# Without videos the image is much smaller: docker build --build-arg VIDEO=no ...
ARG VIDEO=yes

RUN apt-get update \
    && apt-get install --yes --no-install-recommends python3 tini \
    && if [ "$VIDEO" = yes ]; then apt-get install --yes --no-install-recommends ffmpeg firefox-esr \
        fonts-dejavu-core fonts-noto-core fonts-noto-cjk; fi \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home engine \
    && install --directory --owner=engine --group=engine /data

COPY LICENSE /app/
COPY engine /app/engine

USER engine
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 ENGINE_HOST=0.0.0.0 ENGINE_DATA=/data
VOLUME /data
EXPOSE 8090
ENTRYPOINT ["tini", "--", "python3", "-m", "engine"]
