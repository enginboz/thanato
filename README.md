# Thanato

**Abrechnung ärztlicher Leichenschauen**: von der Erfassung über GOÄ-konforme Rechnungen bis zum
Zahlungseingang. Mandantenfähig, mit Datenschutz als Grundeigenschaft statt als Nachtrag.

> **Status: Stufe 0 – Fundament.** Login, Mandantentrennung, Praxisdaten, CI und Deployment stehen.
> Die Fachfunktionen folgen stufenweise, siehe [Roadmap](docs/roadmap.md).

## Warum dieses Projekt

Nach einer Leichenschau muss eine Rechnung nach GOÄ gestellt werden: Grundgebühr, Zuschläge nach
Uhrzeit und Wochentag, Wegegeld oder Reiseentschädigung je nach Entfernung. Je nach Fall geht sie an
Angehörige, ein Bestattungsinstitut oder eine Behörde. Thanato bildet diesen Ablauf vollständig ab
und ist aus einer Anwendung entstanden, die ich selbst produktiv nutze.

## Architektur

```
┌──────────── React + TypeScript (Vite, TanStack Query) ────────────┐
│   typisierter API-Client, generiert aus dem OpenAPI-Schema         │
└───────────────────────────────┬────────────────────────────────────┘
                                │ /api (Session-Cookie, CSRF-Header)
┌───────────────────────────────┴────────────────────────────────────┐
│ FastAPI  ──  domain/ (reines Python, ohne Framework)               │
│              Adapter: Mail, Buchhaltung, Routing, KI  (ab Stufe 2) │
└───────────────────────────────┬────────────────────────────────────┘
                                │ SET LOCAL app.mandant_id
┌───────────────────────────────┴────────────────────────────────────┐
│ PostgreSQL mit Row-Level-Security: jede Zeile gehört einem Mandanten│
└────────────────────────────────────────────────────────────────────┘
```

Wichtige Entscheidungen sind als [Architecture Decision Records](docs/adr/) festgehalten:

- [0001 – Fachlicher Kern, Adapter außen](docs/adr/0001-fachlicher-kern.md)
- [0002 – Mandantentrennung per Row-Level-Security](docs/adr/0002-mandantentrennung-rls.md)
- [0003 – Server-Sessions statt JWT](docs/adr/0003-sessions-statt-jwt.md)
- [0004 – Ein Container für API und Frontend](docs/adr/0004-ein-container.md)

## Was schon da ist

- **Mandantentrennung in der Datenbank:** Selbst eine Abfrage ohne `WHERE mandant_id = …` sieht nur
  eigene Daten. Tests belegen das, und die App verweigert den Start mit einer DB-Rolle, die RLS umgehen könnte.
- **Login** mit Argon2-Passwort-Hashes, serverseitigen Sitzungen (nur Token-Hashes in der DB) und
  CSRF-Schutz.
- **Praxisdaten pro Mandant** statt in Umgebungsvariablen, inklusive IBAN-Prüfziffernvalidierung.
- **Ende-zu-Ende typisiert:** Pydantic → OpenAPI → TypeScript. Die CI schlägt fehl, wenn Schema und
  Client auseinanderlaufen.
- **CI:** Secret-Scan, ruff, mypy (strict), pytest gegen echtes PostgreSQL, oxlint, TypeScript,
  Vitest und ein Multi-Arch-Image (amd64 + arm64 für den Raspberry Pi).

## Schnellstart

Voraussetzungen: Docker, [uv](https://docs.astral.sh/uv/), Node 22.

```bash
make db                            # PostgreSQL in Docker
cp backend/.env.example backend/.env
make demo                          # Demo-Praxis anlegen (erfundene Daten)
make dev-backend                   # Terminal 1: API auf :8000
cd frontend && npm ci && cd ..
make dev-frontend                  # Terminal 2: http://localhost:5173
```

Login: `demo@thanato.example` / `demo-passwort-123`

Weitere Details: [Entwicklung](docs/entwicklung.md) · [Betrieb](docs/betrieb.md)

## Datenschutz

Thanato verarbeitet Gesundheitsdaten (Art. 9 DSGVO). Dieses Repository und jede öffentliche Demo
enthalten ausschließlich erfundene Daten. Laufzeitdaten wie PDFs und Datenbank-Dumps sind per
`.gitignore` ausgeschlossen, und ein Secret-Scan läuft vor jedem Commit und in der CI.
