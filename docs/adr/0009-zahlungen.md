# 0009 – Zahlungen

**Status:** angenommen

## Kontext
Bisher kannte eine Rechnung nur „bezahlt am“. Tatsächlich zahlen Institute und Behörden oft mehrere
Fälle mit einer Überweisung, und die Altanwendung hat jede Zahlung zusätzlich in Actual Budget
gebucht. Für beides – und für den späteren Abgleich mit dem Kontoauszug – braucht es den
Zahlungseingang als eigenen Datensatz.

## Entscheidung

**Zahlung als eigener Datensatz** (`zahlung`) mit Eingangsdatum, Betrag, optionalem Zahler und
Verwendungszweck sowie der Quelle (von Hand bzw. Kontoauszug). Über `zahlungsposten` begleicht sie
eine oder mehrere Rechnungen – eine **Sammelzahlung** ist einfach eine Zahlung mit mehreren Posten.

**Rechnungen werden vollständig beglichen.** Teilzahlungen kommen bisher nicht vor und sind nicht
vorgesehen; das Datenmodell ließe sie später zu. Weicht der Betrag von der Summe der Rechnungen ab,
muss das ausdrücklich bestätigt werden (`domain/zahlung.py`). Die Rechnungen gelten dann trotzdem
als bezahlt, die Differenz steht im Verlauf.

**Der Zahler ist optional.** In Actual steht ohnehin „Leichenschau“ als Empfänger; den Namen von Hand
einzutragen kostet Zeit und stimmt mit dem Rechnungsempfänger oft nicht überein. Beim Abgleich mit
dem Kontoauszug kommt er ohne Zutun aus der Bankzeile.

**Erfassen** geht einzeln auf der Auftragsseite oder gesammelt über Auswahl in den offenen Posten –
mit demselben Formular. Eine Zahlung erledigt wie bisher Wiedervorlage und geplante Mahnschreiben.

**Buchung in Actual Budget** – optional je Praxis (Praxisdaten → Buchhaltung). Jede Zahlung wird
eine Buchung: Empfänger „Leichenschau“, Vermerk mit den Rechnungsnummern, aufgeteilt nach
Prozentsätzen auf Kategorien (etwa Rücklagen für Steuer, Versorgungswerk, Kammer), der Rest in eine
Einnahmen-Kategorie. Gerundet wird je Anteil auf den Cent, der Rest bekommt die Differenz
(`domain/buchung.py`). Kategorienamen enthalten `{jahr}` bzw. `{jj}`, weil Kategorien oft jährlich
neu angelegt werden; die ID wird beim Buchen über den Namen nachgeschlagen.

- **Über Warteschlange und Worker** wie der Versand (ADR 0006): Das Erfassen wartet nie auf Actual.
- **Höchstens einmal:** Die Buchung trägt die Kennung der Zahlung (`imported_id`); gibt es sie in
  Actual schon, wird nicht erneut gebucht.
- **Keine stillen Kategorien:** Fehlt eine Kategorie (etwa fürs neue Jahr), scheitert die Buchung mit
  einer klaren Meldung, statt sie anzulegen; die Zahlung bleibt erfasst und lässt sich nach der
  Korrektur erneut buchen. Ein Verbindungstest prüft Konto und Kategorien des laufenden Jahres.
- Angebunden über `actualpy` hinter einem Port, mit Fake für Tests und Demo.

**Abgleich mit dem Kontoauszug** (CSV der Bank, `domain/kontoauszug.py`). Berücksichtigt werden nur
Gutschriften. Rechnungsnummern im Verwendungszweck werden tolerant erkannt (`LS-1337`, `LS 869`,
`NR. LS-1352 … NR. LS-1370`; ein folgendes Datum zählt nicht als Version), eine alte Nummer nach
Storno und Neuausstellung führt zur offenen Rechnung desselben Auftrags. *Sicher* ist eine Zuordnung,
wenn die Summe passt; *vermutlich*, wenn der Betrag abweicht oder ohne Nummer genau eine Rechnung
über den Betrag offen ist – diese übernimmt nur, wer sie selbst auswählt.

- **Datenschutz:** Der Auszug enthält alle Kontobewegungen. Er wird nur im Arbeitsspeicher
  ausgewertet; gespeichert werden allein übernommene Zahlungen (mit Bankname und Zweck).
- **Keine Doppelten:** Jede Bankzeile hat einen Fingerabdruck (Datum, Name, Zweck, Betrag, Saldo);
  eine schon übernommene Zeile wird erkannt und nicht erneut erfasst.

## Konsequenzen
- Die Buchung nach Actual (nächster Schritt) hängt an der Zahlung, nicht an der Rechnung: eine
  Sammelzahlung wird eine Buchung, wie auf dem Konto.
- `rechnung.bezahlt_am` bleibt erhalten (Anzeige, offene Posten) und entspricht dem Eingangsdatum.
- Vor dieser Änderung als bezahlt markierte Rechnungen haben keinen Zahlungsdatensatz; Zahlungen,
  die vor dem Einrichten von Actual erfasst wurden, werden nicht nachträglich gebucht.
