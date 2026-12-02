# 0008 – Wiedervorlage

**Status:** angenommen

## Kontext
Manche Fälle stocken, ohne dass das System etwas falsch macht: Die Angehörigen sind unbekannt und
müssen beim Nachlassgericht oder bei der Polizei erfragt werden, eine Rechnung liegt beim Sozialamt
oder wartet auf die Genehmigung einer Betreuerin. Die Praxis muss irgendwann nachfassen, aber kein
Status bildet „ich warte auf etwas und will mich am Tag X wieder kümmern“ ab. Die Altanwendung hatte
dafür einen Status mit Fälligkeitsdatum, der Statusmaschine und Mahnwesen vermischte.

## Entscheidung

**Kein Status, sondern ein Datum mit Notiz am Auftrag.** Die Wiedervorlage ist unabhängig vom
Status: Sie passt zu einem erfassten Auftrag ohne Empfänger ebenso wie zu einer versendeten
Rechnung. Die Statusmaschine (`domain/status.py`) bleibt unverändert.

**Sie erinnert nur.** Keine Mails, kein Versand, keine Wirkung auf das Mahnwesen. Wer zusätzlich
nicht mahnen will, setzt die Mahnpause an der Rechnung – bewusst ein zweiter Schalter, weil beides
unabhängig vorkommt (Ratenzahlung ohne Nachfassen, Nachfassen bei laufender Mahnung).

**Erledigen mit Ergebnis.** Wer eine Wiedervorlage abschließt, kann ein Ergebnis vermerken und
gleich einen neuen Termin setzen; beides landet im Verlauf. So bleibt nachvollziehbar, wann wer
nachgefragt hat. Ein Zahlungseingang erledigt die Wiedervorlage automatisch.

**Fällig ab dem Tag selbst**, berechnet, nicht gespeichert. Ein neu gesetzter Termin darf nicht in
der Vergangenheit liegen; ein übernommener, schon fälliger Termin bleibt beim Ändern der Notiz
erhalten (Datenübernahme aus der Altanwendung). Die Regeln liegen in `domain/wiedervorlage.py`.

## Konsequenzen
- Fällige Wiedervorlagen stehen in der Übersicht unter „Zu tun“ (ADR 0011); die Auftragsliste hat einen
  eigenen Filter. Ein künftiger Termin stellt den Auftrag in der Übersicht zurück.
- Je Auftrag gibt es genau eine Wiedervorlage; mehrere parallele Aufgaben wären eine Erweiterung.
- Benachrichtigungen (z. B. eine Mail am Morgen) sind bewusst nicht enthalten.
