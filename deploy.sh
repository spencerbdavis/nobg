#!/usr/bin/env bash
# Sync the server side to your box and (re)start it. Usage: ./deploy.sh [--public]
# Target comes from NOBG_HOST (e.g. user@homeserver), or from a gitignored .env.deploy file.
set -euo pipefail
cd "$(dirname "$0")"
# Variables already set in the environment win over .env.deploy.
_host="${NOBG_HOST:-}"; _dir="${NOBG_DIR:-}"
[ -f .env.deploy ] && . ./.env.deploy
HOST="${_host:-${NOBG_HOST:?set NOBG_HOST=user@host (or put it in .env.deploy)}}"; DIR="${_dir:-${NOBG_DIR:-nobg}}"
rsync -az --delete --exclude __pycache__ server db tools docker-compose.yml fetch-models.sh smoke.sh .env.example .dockerignore "$HOST:$DIR/"
ssh "$HOST" bash -s -- "$DIR" "${1:-none}" <<'REMOTE'
set -euo pipefail
cd "$1"
# Own buildx state: another tool on the box (e.g. a CI helper running as root) may share ~/.docker/buildx and leave
# root-owned files there, which makes `docker compose build` fail with "permission denied".
export BUILDX_CONFIG="${BUILDX_CONFIG:-$HOME/.docker/buildx-nobg}"
mkdir -p data/postgres
[ -f .env ] || { cp .env.example .env; sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env; chmod 600 .env; echo "created .env"; }
./fetch-models.sh
profile=""; [ "$2" = "--public" ] && profile="--profile public"
docker compose $profile up -d --build --remove-orphans
docker image prune -f >/dev/null
docker compose ps
REMOTE
