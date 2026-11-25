# 0001 – Fachlicher Kern, Adapter außen

**Status:** angenommen

## Kontext
In der Altanwendung lag die Fachlogik (Gebührenberechnung, Empfängerermittlung, Statuswechsel)
verteilt in Routen und Templates, vermischt mit Datenbank-Commits und Mailversand. Dadurch war sie
schwer zu testen und an mehreren Stellen doppelt implementiert.

## Entscheidung
- `thanato.domain` enthält reines Python: keine Imports von FastAPI, SQLAlchemy oder HTTP-Clients.
  Gebühren, Zuschläge und Statusübergänge sind dort als Funktionen über einfachen Datentypen
  definiert und vollständig unit-getestet.
- Externe Systeme (Mail, Buchhaltung, Geocoding/Routing, später KI) werden über schmale
  Schnittstellen (Ports) angesprochen. Für jede gibt es eine Fake-Implementierung für Tests und die
  öffentliche Demo.
- Die API-Schicht übersetzt nur zwischen HTTP, Datenbank und Domain.

## Konsequenzen
- Die wertvollste Logik ist ohne Datenbank in Millisekunden testbar.
- Integrationen lassen sich pro Mandant ein- und ausschalten oder austauschen.
- Etwas mehr Abbildungscode zwischen ORM-Modellen und Domain-Typen.
