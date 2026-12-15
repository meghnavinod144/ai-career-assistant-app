FROM node:24-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY --from=web /web/dist ./web/dist
RUN useradd -m runner && mkdir data && chown runner data
EXPOSE 8020
# Online storage arrives owned by root. Hand it to "runner", then run the app without root rights.
CMD ["sh", "-c", "chown -R runner \"${RAILWAY_VOLUME_MOUNT_PATH:-/srv/data}\" && exec setpriv --reuid runner --regid runner --init-groups --no-new-privs env HOME=/home/runner python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8020}"]
