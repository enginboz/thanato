# 0002 – Mandantentrennung per PostgreSQL Row-Level-Security

**Status:** angenommen

## Kontext
Thanato soll mehrere Praxen (Mandanten) bedienen können. Es geht um Gesundheitsdaten: Ein
vergessenes `WHERE mandant_id = …` in einer einzigen Abfrage wäre ein meldepflichtiger
Datenschutzvorfall.

## Entscheidung
- Jede mandantenbezogene Tabelle hat eine Spalte `mandant_id` sowie
  `ENABLE` und `FORCE ROW LEVEL SECURITY` mit einer Policy auf `current_setting('app.mandant_id')`.
- Die Anwendung setzt den Wert per `set_config(…, is_local => true)` zu Beginn **jeder**
  Transaktion (SQLAlchemy-Event `after_begin`). Er gilt nur transaktionslokal und kann deshalb
  nicht über den Connection-Pool in fremde Anfragen gelangen.
- Ohne gesetzten Mandanten liefert die Policy keine Zeilen (fail closed).
- Die App läuft mit einer Rolle ohne `SUPERUSER`/`BYPASSRLS` und prüft das beim Start; andernfalls
  verweigert sie den Start.
- Mandanten-, Benutzer- und Sitzungstabellen sind bewusst global: Sie werden für den Login gebraucht,
  bevor der Mandant bekannt ist.

## Konsequenzen
- Die Trennung gilt auch für Code, der sie vergisst, für Ad-hoc-Abfragen und spätere Reports.
- Tests prüfen ausdrücklich ungefilterte Abfragen und Schreibversuche in fremde Mandanten.
- Migrationen müssen für neue Tabellen die Policy mit anlegen (Vorlage in der ersten Migration).
- Admin-Auswertungen über alle Mandanten hinweg brauchen eine eigene, bewusst privilegierte Rolle.
