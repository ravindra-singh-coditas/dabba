#!/bin/sh
# Build and start Dabba in Podman with example data: http://127.0.0.1:8000
set -e
cd "$(dirname "$0")/.."
./scripts/db.sh
podman build -q -t dabba -f backend/Containerfile backend
for c in api worker; do podman rm -f "dabba-$c" >/dev/null 2>&1 || true; done
run="podman run -d --network dabba -e DABBA_ENV=dev -e DABBA_DATABASE_URL=postgresql://dabba:dabba@dabba-db:5432/dabba"
$run --name dabba-api -p 127.0.0.1:8000:8000 dabba >/dev/null
until curl -fs http://127.0.0.1:8000/health >/dev/null; do sleep 1; done
$run --name dabba-worker dabba python -m dabba.worker >/dev/null
podman exec dabba-api python -m dabba.seed
echo "Open http://127.0.0.1:8000"
