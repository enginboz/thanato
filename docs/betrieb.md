# Betrieb

## Erstinstallation (z. B. Raspberry Pi)

Solange das Repository privat ist, ist auch das Image privat. Der Server braucht dann ein
GitHub-Token (classic) **nur mit `read:packages`** und meldet sich einmal an:
`docker login ghcr.io -u <github-name>`. Das Token widerrufen, sobald Repository und Image
öffentlich sind.

```bash
mkdir -p ~/thanato && cd ~/thanato
# deploy/compose.prod.yaml und deploy/postgres-init.sh hierher kopieren
cat > .env <<'ENV'
THANATO_IMAGE=ghcr.io/enginboz/thanato:latest
# Port auf 127.0.0.1, falls 8000 schon belegt ist:
# THANATO_PORT=8001
POSTGRES_ADMIN_PASSWORD=<zufällig, lang>
THANATO_DB_PASSWORD=<zufällig, lang>
# Automatische Fahrstrecke (sonst werden Kilometer manuell eingetragen):
THANATO_ENTFERNUNG=ors
THANATO_ORS_API_KEY=<Schlüssel aus account.heigit.org>
THANATO_NOMINATIM_USER_AGENT=Thanato/1.0 (<Kontakt-E-Mail>)
# E-Mail-Versand: ohne diese beiden Zeilen wird nichts verschickt (Fake-Modus)
THANATO_MAILVERSAND=smtp
THANATO_GEHEIMSCHLUESSEL=<Ausgabe von: docker run --rm ghcr.io/enginboz/thanato thanato schluessel-erzeugen>
ENV
chmod 600 .env
docker compose -f compose.prod.yaml up -d

# Ersten Mandanten und Benutzer anlegen
docker compose -f compose.prod.yaml exec app thanato mandant-anlegen "Meine Praxis"
docker compose -f compose.prod.yaml exec app thanato benutzer-anlegen --mandant <ID> --email … --name …
```

Neben der App läuft der **Versand-Worker** (`worker` in der Compose-Datei). Er verschickt fällige
E-Mails und beendet sich bei `docker compose stop` sauber. Die SMTP-Zugangsdaten werden in der App
unter **Praxisdaten → E-Mail-Versand** hinterlegt (Testmail-Knopf vorhanden).

**Den Geheimschlüssel sicher aufbewahren** (z. B. im Passwortmanager): Ohne ihn lassen sich
gespeicherte SMTP-Passwörter nicht mehr entschlüsseln und müssen neu eingegeben werden.

Die App lauscht nur auf `127.0.0.1:8000` (bzw. `THANATO_PORT`). Für den Zugriff einen HTTPS-Proxy
davorsetzen, z. B. nginx mit Let's-Encrypt-Zertifikat und `allow`/`deny` auf das Heimnetz,
`tailscale serve --bg 8000` (nur im eigenen Tailnet erreichbar) oder Caddy.

## Update

```bash
docker compose -f compose.prod.yaml pull && docker compose -f compose.prod.yaml up -d
```

Migrationen laufen beim Start automatisch.

## Backup

Vor dem ersten produktiven Einsatz einrichten (Stufe 2): täglicher `pg_dump` plus die
Dokumentenablage, verschlüsselt außer Haus (z. B. restic).
