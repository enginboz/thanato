# 0004 – Ein Container für API und Frontend

**Status:** angenommen

## Kontext
Zielumgebung ist ein Raspberry Pi mit einer Instanz. Getrennte Container für Frontend, API und
Reverse-Proxy brächten mehr bewegliche Teile ohne Nutzen.

## Entscheidung
- Ein Multi-Stage-Dockerfile baut das Frontend und kopiert es ins Python-Image. FastAPI liefert
  `/api/*` und die statischen Dateien aus, alle anderen Pfade fallen auf `index.html` zurück.
- Migrationen laufen beim Containerstart (`alembic upgrade head`).
- TLS terminiert ein vorgeschalteter Proxy (Caddy oder Tailscale Serve).
- Die CI baut das Image für amd64 und arm64.

## Konsequenzen
- Deployment = `docker compose pull && docker compose up -d`.
- Bei mehreren Instanzen müssten Migrationen in einen separaten Job wandern.
