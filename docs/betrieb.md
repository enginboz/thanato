# Betrieb

## Erstinstallation (z. B. Raspberry Pi)

```bash
mkdir -p ~/thanato && cd ~/thanato
# deploy/compose.prod.yaml und deploy/postgres-init.sh hierher kopieren
cat > .env <<'ENV'
THANATO_IMAGE=ghcr.io/enginboz/thanato:latest
POSTGRES_ADMIN_PASSWORD=<zufällig, lang>
THANATO_DB_PASSWORD=<zufällig, lang>
# Automatische Fahrstrecke (sonst werden Kilometer manuell eingetragen):
THANATO_ENTFERNUNG=ors
THANATO_ORS_API_KEY=<Schlüssel aus account.heigit.org>
THANATO_NOMINATIM_USER_AGENT=Thanato/1.0 (<Kontakt-E-Mail>)
ENV
chmod 600 .env
docker compose -f compose.prod.yaml up -d

# Ersten Mandanten und Benutzer anlegen
docker compose -f compose.prod.yaml exec app thanato mandant-anlegen "Meine Praxis"
docker compose -f compose.prod.yaml exec app thanato benutzer-anlegen --mandant <ID> --email … --name …
```

Die App lauscht nur auf `127.0.0.1:8000`. Für den Zugriff einen HTTPS-Proxy davorsetzen, z. B.
`tailscale serve --bg 8000` (nur im eigenen Tailnet erreichbar) oder Caddy.

## Update

```bash
docker compose -f compose.prod.yaml pull && docker compose -f compose.prod.yaml up -d
```

Migrationen laufen beim Start automatisch.

## Backup

Vor dem ersten produktiven Einsatz einrichten (Stufe 2): täglicher `pg_dump` plus die
Dokumentenablage, verschlüsselt außer Haus (z. B. restic).
