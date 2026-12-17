#!/bin/sh
# Start the local development database in Podman.
set -e
podman info >/dev/null 2>&1 && podman machine inspect --format '{{.State}}' 2>/dev/null | grep -q running || podman machine start || true
podman network exists dabba || podman network create dabba >/dev/null
podman start dabba-db 2>/dev/null || podman run -d --name dabba-db --network dabba -p 127.0.0.1:5544:5432 \
  -e POSTGRES_USER=dabba -e POSTGRES_PASSWORD=dabba -e POSTGRES_DB=dabba \
  -v dabba-pg:/var/lib/postgresql/data docker.io/library/postgres:17-alpine
until podman exec dabba-db pg_isready -U dabba >/dev/null 2>&1; do sleep 1; done
echo "Database ready on 127.0.0.1:5544"
