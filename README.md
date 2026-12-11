# Thanato

[![CI](https://github.com/enginboz/thanato/actions/workflows/ci.yml/badge.svg)](https://github.com/enginboz/thanato/actions/workflows/ci.yml)
[![Lizenz: AGPL-3.0](https://img.shields.io/badge/Lizenz-AGPL--3.0-blue.svg)](LICENSE)

**Abrechnung ärztlicher Leichenschauen**: von der Erfassung über GOÄ-konforme Rechnungen und den
Versand bis zum Zahlungseingang. Mandantenfähig, mit Datenschutz als Grundeigenschaft statt als
Nachtrag.

> **Status: im produktiven Einsatz** seit November 2026 – hat eine selbstgebaute Altanwendung
> abgelöst, deren Daten vollständig übernommen wurden. Aufträge erfassen, nach GOÄ abrechnen,
> Rechnungen freigeben und zum geplanten Termin versenden, offene Posten verfolgen und behutsam
> mahnen, Zahlungen aus dem Kontoauszug zuordnen und in die Buchhaltung buchen, Beauftragungen bei
> Instituten erfragen. Als Nächstes: KI-Komponenten, siehe [Roadmap](docs/roadmap.md).
>
> **Wie es entstanden ist und warum es so gebaut ist:** [Fallstudie](docs/fallstudie.md)

| | |
|---|---|
| ![Startseite mit „Zu tun“ und „Im Blick“](docs/bilder/startseite.png) | ![Auftrag mit Rechnung, Wiedervorlage, Anlagen und Verlauf](docs/bilder/auftrag.png) |
| **Übersicht** – nur, was zu tun ist; alles andere neutral im Blick | **Auftrag** – Rechnung, Zahlungsstand, Anlagen und lückenloser Verlauf |
| ![Offene Posten mit fälligen Mahnschreiben](docs/bilder/offene-posten.png) | ![Rechnung als PDF/A mit GOÄ-Positionen und GiroCode](docs/bilder/rechnung.png) |
| **Offene Posten** – fällige Mahnschreiben zur Freigabe, Abgleich mit dem Kontoauszug | **Rechnung** – PDF/A mit GOÄ-Positionen und GiroCode |

<sub>Alle Daten in Bildern, Tests und Demo sind erfunden.</sub>

<details>
<summary><strong>In English</strong></summary>

**Thanato** handles billing for post-mortem examinations by physicians in Germany: recording the
case, calculating fees under the German medical fee schedule (GOÄ), releasing and sending
invoices, tracking open items, gentle dunning, matching bank statements and booking payments. It
has been in production since November 2026 and replaced a self-built predecessor, with all data
migrated.

Highlights: multi-tenancy enforced by PostgreSQL row-level security, a framework-free domain core
with property-based tests, immutable invoices (PDF/A with an EPC QR code), an outbox with
at-most-once delivery, and a start page that only shows what actually needs action. Stack:
Python 3.12, FastAPI, SQLAlchemy 2, PostgreSQL, React, TypeScript, Typst, Docker on a Raspberry Pi.

**Why German?** The domain is inherently German – fee schedule, legal deadlines, letters to
grieving families. Code identifiers, docs and commits use its terms (*Leichenschau*, *Wegegeld*,
*Mahnung*) instead of artificial translations, so the code reads like the domain it models.

The [case study](docs/fallstudie.md) (German) explains the decisions; architecture decisions are
recorded as [ADRs](docs/adr/). All data in screenshots, tests and the demo is fictional.

</details>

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
│              Adapter: Mail, Buchhaltung, Routing (KI ab Stufe 6)   │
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
- [0005 – Gebührenberechnung und unveränderliche Rechnungen](docs/adr/0005-gebuehrenberechnung.md)
- [0006 – Versand über Outbox, Worker und geplante Termine](docs/adr/0006-versand-outbox.md)
- [0007 – Mahnwesen](docs/adr/0007-mahnwesen.md)
- [0008 – Wiedervorlage](docs/adr/0008-wiedervorlage.md)
- [0009 – Zahlungen](docs/adr/0009-zahlungen.md)
- [0010 – Anfragen an Institute](docs/adr/0010-anfragen.md)
- [0011 – Startseite: „Zu tun“ statt Dauer-Alarm](docs/adr/0011-startseite.md)
- [0012 – Rechnung an den Nachlass über das Nachlassgericht](docs/adr/0012-nachlass.md)

## Was schon da ist

- **Startseite „Zu tun“:** nur, was eine Handlung braucht – fällige Mahnschreiben, Druckliste,
  Freigaben, Wiedervorlagen, Institute, bei denen nachgefasst werden muss, Fehler. Bewusst
  Zurückgestelltes (mit Wiedervorlage) und laufende Fristen stehen neutral „im Blick“.
  Zahlt ein Institut nicht, stellt ein Dialog die Rechnung in einem Schritt auf die Angehörigen um.
  Kein Dauer-Alarm (ADR 0011).
- **Mahnwesen mit Augenmaß:** Zahlungserinnerung 10 Tage nach Ablauf des Zahlungsziels, Mahnung
  nach Ablauf der neuen Frist – nur an Angehörige, ohne Gebühren, immer erst nach Freigabe. Danach
  von Hand ausbuchen; eine spätere Zahlung lässt sich weiterhin erfassen (ADR 0007).
- **Wiedervorlage:** Datum und Notiz am Auftrag für Fälle, die warten (Angehörige unbekannt,
  Zahlung beim Amt). Fällige erscheinen über der Auftragsliste; erledigen mit Ergebnis im Verlauf
  (ADR 0008).
- **Zahlungen:** Zahlungseingang als eigener Datensatz, einzeln oder als Sammelzahlung über mehrere
  Rechnungen; ein abweichender Betrag muss bestätigt werden. Optional automatische Buchung in
  Actual Budget, aufgeteilt auf Rücklagen-Kategorien – über einen Worker, höchstens einmal, mit
  klarer Meldung, wenn eine Kategorie fehlt. **Abgleich mit dem Kontoauszug** (CSV der Bank):
  Rechnungsnummern im Verwendungszweck werden erkannt, Sammelzahlungen zugeordnet, nichts doppelt
  übernommen – und die Datei nie gespeichert (ADR 0009).
- **Anfragen an Institute:** Vor der Rechnung bestätigen lassen, dass ein Institut wirklich
  beauftragt wurde – eine Mail je Institut mit allen Fällen, Wiedervorlage für die Antwort, bis
  dahin keine Rechnung an das Institut. Bestätigungen mehrerer Fälle lassen sich gesammelt erfassen;
  ist kein Institut bekannt, fragt Thanato bei einer Auskunftsstelle nach (ADR 0010).
- **Anlagen:** Dateien am Auftrag (Schreiben, Fotos, E-Mails als `.eml`) in der Datenbank – mit
  Mandantentrennung und Sicherung. Im Browser angezeigt werden nur am Inhalt erkannte PDFs und
  Bilder, alles andere wird heruntergeladen.
- **Offene Posten:** versendete, unbezahlte Rechnungen mit Tagen seit Versand und Verzug
  (30 Tage nach Zugang, bei Post mit Laufzeit) – berechnet, nie gespeichert.
- **Versand mit Freigabe:** Rechnungen werden geprüft und freigegeben und gehen nach einer Wartefrist
  (Werktage, 9 Uhr) automatisch hinaus – per E-Mail über einen Worker mit Wiederholungen und
  „höchstens einmal“-Garantie, per Brief mit Begleitschreiben über eine Druckliste. Das tatsächlich
  versendete PDF wird archiviert (ADR 0006).
- **GOÄ-Berechnung als reiner Fachkern:** versionierte Gebührenordnung, Zeitzuschläge mit klar
  definierten Grenzen, Feiertage je Bundesland, Wegegeld bzw. Reiseentschädigung. Abgesichert durch
  Grenzfalltests und Property-Tests (hypothesis) über zufällige Fälle.
- **Unveränderliche Rechnungen:** Positionen und Schnappschüsse von Empfänger und Praxisdaten werden
  gespeichert. Korrekturen laufen über Storno und Neuausstellung. Das PDF ist archivtaugliches
  PDF/A, erzeugt mit Typst aus fertig formatierten Daten (keine Template-Injection).
- **Rechnungsempfänger nach Regel:** automatisch das Bestattungsinstitut, sofern es Rechnungen
  annimmt, sonst die erste Angehörige mit E-Mail, dann mit Postanschrift. Jederzeit übersteuerbar;
  festgelegt wird erst beim Erstellen der Rechnung. Institute lassen sich direkt aus dem Auftrag
  heraus anlegen.
- **Beteiligte Stellen:** Behörden (z. B. Polizei) und Betreuer/innen am Auftrag, direkt dort
  anlegbar. Aus ihnen wird im Sonderfall der Rechnungsempfänger gewählt; Betreuer/innen werden
  persönlich angeredet, aber nie automatisch gemahnt.
- **Erben unbekannt:** Rechnung an den Nachlass, per Brief an das Nachlassgericht mit der Bitte,
  die Erben mitzuteilen. Statt Mahnungen eine Wiedervorlage nach drei Monaten; sind die Erben
  bekannt, geht die Rechnung neu an sie.
- **GiroCode auf jeder Rechnung** (EPC-QR): Banking-Apps übernehmen Empfänger, IBAN, Betrag und
  Verwendungszweck. Der Kontoinhaber ist einstellbar, damit die Empfängerüberprüfung der Bank
  nicht warnt. Der Inhalt wird im Test gegen den EPC-Standard geprüft.
- **Statusmaschine** für Aufträge (erfasst → freigegeben → versendet → bezahlt) mit Verlauf: wer
  hat wann was getan. Alle Status von Auftrag, Rechnung und Versand: [docs/status.md](docs/status.md).
- **Adressvorschläge beim Tippen** aus den bereits bekannten Adressen der Praxis (ab Wortanfang,
  PLZ oder Institutsname, sortiert nach Häufigkeit). Die Suche läuft serverseitig; kein Tastendruck
  verlässt die eigene Infrastruktur.
- **Adressprüfung beim Ausfüllen:** warnt bei unbekannten oder abweichenden Adressen und bietet
  Korrekturen per Klick an, sperrt aber nie (OpenStreetMap kennt nicht jede Hausnummer).
- **Fahrstrecke automatisch** über Nominatim und openrouteservice, als austauschbarer Adapter mit
  Fake für Tests und Demo. Ändert sich der Einsatzort, wird eine berechnete Strecke verworfen.
- **Mandantentrennung bis in die Fremdschlüssel:** Verweise zwischen Tabellen enthalten die
  `mandant_id`, denn Postgres prüft Fremdschlüssel an Row-Level-Security vorbei.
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

Weitere Details: [Status und Abläufe](docs/status.md) · [Entwicklung](docs/entwicklung.md) ·
[Betrieb](docs/betrieb.md)

## Datenschutz

Thanato verarbeitet Gesundheitsdaten (Art. 9 DSGVO). Dieses Repository und jede öffentliche Demo
enthalten ausschließlich erfundene Daten. Laufzeitdaten wie PDFs und Datenbank-Dumps sind per
`.gitignore` ausgeschlossen, und ein Secret-Scan läuft vor jedem Commit und in der CI.

## Lizenz

[GNU Affero General Public License v3.0](LICENSE) oder neuer. Wer Thanato verändert und als Dienst
im Netz anbietet, muss den geänderten Quellcode seinen Nutzern ebenfalls zugänglich machen.
