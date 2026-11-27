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
# Nur bei einer eigenen, veränderten Fassung (AGPL § 13: Link „Quellcode“ im Fuß der App):
# THANATO_QUELLCODE_URL=https://github.com/<ihr-konto>/thanato
ENV
chmod 600 .env
docker compose -f compose.prod.yaml up -d

# Ersten Mandanten und Benutzer anlegen
docker compose -f compose.prod.yaml exec app thanato mandant-anlegen "Meine Praxis"
docker compose -f compose.prod.yaml exec app thanato benutzer-anlegen --mandant <ID> --email … --name …
```

Läuft Actual Budget auf demselben Server, müssen App und Worker dessen Docker-Netz erreichen
(z. B. in einer `compose.override.yaml`: `networks: [default, actual_default]`); in Thanato
lautet der Server dann `http://<Dienstname>:5006`.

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

## Sicherung

Thanato hat keine Dateiablage: Rechnungsdaten und die tatsächlich versendeten PDFs liegen in der
Datenbank. Zu sichern sind daher nur

- die Datenbank (`pg_dump`),
- die `.env` – sie enthält `THANATO_GEHEIMSCHLUESSEL`, ohne den gespeicherte SMTP-Passwörter
  nicht mehr lesbar sind,
- die Compose-Dateien.

Bewährt hat sich ein nächtlicher Cron-Lauf, der den Dump zusammen mit diesen Dateien in ein
verschlüsseltes [Borg](https://www.borgbackup.org/)-Repository schreibt (`repokey-blake2`,
Aufbewahrung z. B. 14 täglich, 8 wöchentlich, 24 monatlich) und bei einem Fehler eine Mail
verschickt:

```bash
docker compose exec -T db pg_dump -U postgres --format=custom thanato > thanato.dump
borg create --compression zstd,6 ::thanato-{now:%Y-%m-%dT%H:%M} thanato.dump .env compose*.yaml
borg prune --keep-daily 14 --keep-weekly 8 --keep-monthly 24 && borg compact
```

**Passphrase und Schlüssel** (`borg key export <repo>`) gehören zusätzlich in einen
Passwortmanager – ohne beide ist die Sicherung wertlos.

### Kopie außer Haus

Gegen Defekt, Diebstahl oder Brand geht dasselbe Archiv anschließend in ein zweites
Borg-Repository bei einem Speicherdienst in der EU (z. B. BorgBase; Borg läuft dort direkt, der
kostenlose Tarif reicht bei Weitem). Bewährt:

- **Eigener SSH-Schlüssel nur für die Sicherung**, beim Anbieter mit **Nur-Anhängen-Recht**
  (append-only). Wer den Server übernimmt, kann damit Archive anlegen, aber keine löschen.
- Deshalb dort **kein `borg prune`** – es gäbe ohnehin keinen Platz frei. Dank Deduplizierung
  wächst das Repository nur langsam; bei Bedarf mit einem Vollzugriffs-Schlüssel ausdünnen.
- **Host-Schlüssel des Anbieters** vor der ersten Verbindung mit dem Fingerabdruck in dessen
  Oberfläche abgleichen und fest eintragen; das Skript verbindet sich mit `BatchMode=yes`.
- **Ausfall-Meldung beim Anbieter** einschalten (z. B. nach 2 Tagen ohne neues Archiv) – sie
  greift auch, wenn der Server selbst nicht mehr läuft und keine Fehlermail schicken kann.

```bash
BORG_REPO=ssh://<nutzer>@<nutzer>.repo.borgbase.com/./repo \
BORG_RSH="ssh -i ~/.ssh/borgbase_thanato -o IdentitiesOnly=yes -o BatchMode=yes" \
    borg create --compression zstd,6 ::thanato-{now:%Y-%m-%dT%H:%M} .
```

Das zweite Repository hat einen eigenen Schlüssel (`repokey` liegt verschlüsselt im Repository,
Passphrase wie lokal); auch ihn mit `borg key export` in den Passwortmanager legen.

### Wiederherstellen

```bash
borg key import <repo> schluessel.txt        # nur nötig, wenn das Repository neu kopiert wurde
borg extract <repo>::<archiv>                 # legt thanato.dump, .env und Compose-Dateien ab
docker compose up -d db                       # mit der wiederhergestellten .env
docker compose exec -T db pg_restore -U postgres -d thanato --clean --if-exists < thanato.dump
docker compose up -d
```

Probe aufs Exempel: den Dump gelegentlich in einen Wegwerf-Container
(`docker run -d -e POSTGRES_PASSWORD=x postgres:17`) einspielen und Zeilenzahlen vergleichen.
