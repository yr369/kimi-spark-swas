#!/bin/bash
# SWAS mk-4 — Deploy script for OCI free tier
# Usage: ./deploy.sh

set -e

echo "=== SWAS mk-4 Deploy ==="
echo "Pulling latest code..."
git pull origin main

echo "Rebuilding containers..."
docker compose up -d --build

echo "Running migrations..."
docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -f /dev/stdin < backend/db/migrations/001_finding_outcomes.sql 2>/dev/null || true

echo "Done! Check logs: docker compose logs -f backend"
