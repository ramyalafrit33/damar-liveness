# DAMAR API on DeployVera: the tree arrives as one archive and is unpacked in place.
# Everything else mirrors the tree's own Dockerfile (same base, same apt set, same
# single-worker uvicorn, same forwarded-allow-ips as HEAD) - only COPY is replaced by ADD
# because GitHub's web uploader carries files, not directory trees.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    DAMAR_RUNTIME=local \
    DAMAR_DATA_DIR=/data \
    PORT=8000

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates nodejs \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/damar
ADD damar-deploy-20261230.tar.gz /srv/damar/
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd -m -u 10001 damar && mkdir -p /data && chown -R 10001:10001 /data /srv/damar
USER 10001

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips '127.0.0.1,::1'"]
