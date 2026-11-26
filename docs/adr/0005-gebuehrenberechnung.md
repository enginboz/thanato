# 0005 – Gebührenberechnung und unveränderliche Rechnungen

**Status:** angenommen

## Kontext
Die Rechnung einer Leichenschau setzt sich aus der Grundgebühr (GOÄ-Nr. 101), Auslagen, Zuschlägen
nach Uhrzeit und Wochentag, Wegegeld bzw. Reiseentschädigung und gegebenenfalls dem Zuschlag für
besondere Todesumstände (GOÄ-Nr. 102) zusammen. In der Altanwendung standen die Beträge als Strings
im Code, und eine Rechnung wurde bei jedem Aufruf neu aus den aktuellen Daten berechnet.

## Entscheidung

**Gebührenordnung als versionierte Daten.** `domain/gebuehren.py` enthält `GOAE_2020` mit allen
Beträgen und einem Gültigkeitsdatum. Maßgeblich ist das Datum der Leistung. Ändert sich die GOÄ,
kommt eine neue Version dazu; die alte bleibt für ältere Fälle erhalten.

**Zeitfenster als halboffene Intervalle `[Beginn, Ende)`:**

| Uhrzeit | Zuschlag | Wegegeld |
|---|---|---|
| 06:00–07:59 | F | nachts |
| 08:00–19:59 | – | tags |
| 20:00–21:59 | F | nachts |
| 22:00–05:59 | G | nachts |

Samstag, Sonntag und gesetzliche Feiertage im Bundesland der Praxis lösen zusätzlich Zuschlag H aus.

**Entfernung:** Wegegeldstufe, 25-km-Grenze und Kilometererstattung richten sich wie in der
Altanwendung nach der kürzesten **Fahrstrecke** (nicht nach der Luftlinie). Ab 26 km tritt die
Reiseentschädigung (2 × km × 0,26 € + 51,13 € Abwesenheitsgeld) an die Stelle des Wegegelds.
Kilometer sind ganze Zahlen (gerundet).

**Geld ist `Decimal`**, gerundet wird kaufmännisch auf Cent, formatiert erst bei der Ausgabe.

**Rechnungen sind unveränderlich.** Beim Erstellen werden gespeichert:
- jede Position mit Betrag (Tabelle `rechnungsposition`),
- die Kennung der Gebührenordnung,
- Schnappschüsse von Empfängeranschrift, Praxisdaten und Leistungsdaten (JSONB).

Das PDF wird aus diesen gespeicherten Daten erzeugt, nicht aus dem aktuellen Auftrag. Korrekturen
laufen über Storno und Neuausstellung (`LS-0042` → `LS-0042-2`). Eine Datenbank-Bedingung erlaubt
pro Auftrag höchstens eine nicht stornierte Rechnung.

## Konsequenzen
- Spätere Änderungen an Stammdaten, Empfänger oder Gebührenordnung verändern keine bestehende Rechnung.
- Die Berechnung ist ohne Datenbank testbar, inklusive Property-Tests über zufällige Fälle.
- An den Minutengrenzen weicht die Berechnung von der Altanwendung ab, die Grenzen teils
  einschließend behandelt hat (dort: 06:00 → G, 08:00 → F, 20:00 → Wegegeld tags).
- Das PDF wird bei jedem Abruf neu gerendert. Ändert sich die Vorlage, sieht eine alte Rechnung
  anders aus, enthält aber dieselben Daten. Für die revisionssichere Ablage wird ab Stufe 2 das
  tatsächlich versendete PDF gespeichert.
