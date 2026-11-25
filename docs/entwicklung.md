# Entwicklung

## Struktur

```
backend/
  src/thanato/
    domain/      Fachlogik, reines Python (ADR 0001)
    api/         FastAPI-Router, Request-/Response-Schemas
    models.py    SQLAlchemy-Modelle
    db.py        Engine, Session, Mandantenkontext (ADR 0002)
    cli.py       Verwaltungsbefehle (`uv run thanato --help`)
  migrations/    Alembic
  tests/         pytest, läuft gegen echtes PostgreSQL
frontend/
  src/api/       generierter Client (schema.d.ts) + React-Query-Hooks
  src/pages/     Seiten
  src/components/
deploy/          Produktions-Compose, Postgres-Init
docs/            ADRs, Roadmap, Betrieb
```

## Datenbank

`make db` startet PostgreSQL 17 auf `127.0.0.1:5433` und legt beim ersten Start an:

- die Rolle `thanato` (Passwort `thanato`, **kein Superuser**, kein BYPASSRLS),
- die Datenbanken `thanato` (Entwicklung) und `thanato_test` (Tests).

Zurücksetzen: `docker compose down -v && make db`.

## API-Änderungen

Nach jeder Änderung an Endpunkten oder Schemas:

```bash
make api   # exportiert openapi.json und generiert frontend/src/api/schema.d.ts
```

Die CI prüft, dass beide Dateien eingecheckt und aktuell sind.

Hinweis: `openapi-typescript` unterstützt noch kein TypeScript 7 und wird deshalb per `npx` mit
fest angegebenen Versionen ausgeführt, nicht als Projektabhängigkeit installiert.

## Neue mandantenbezogene Tabelle

1. Spalte `mandant_id` (FK auf `mandant.id`, `ondelete="CASCADE"`).
2. In der Migration die Policy anlegen: `op.execute(MANDANT_POLICY.format(tabelle="…"))`.
3. Einen Test ergänzen, der eine ungefilterte Abfrage aus einem fremden Mandanten prüft.

## Git-Hooks

```bash
uvx pre-commit install   # gitleaks, ruff, Basis-Checks
```
