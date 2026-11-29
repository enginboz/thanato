# 0007 – Mahnwesen

**Status:** angenommen

## Kontext
Rechnungen gehen überwiegend an Angehörige nach einem Todesfall. Ein Teil zahlt spät, weil die
Rechnung im Trubel untergeht. Mahnungen sollen deshalb freundlich, kostenlos und gut abgewogen sein –
und eine Erinnerung an jemanden, der längst bezahlt hat, wäre besonders unangenehm. Zahlungen werden
von Hand erfasst; der Datenstand kann also ein paar Tage hinterherhinken.

## Entscheidung

**Zwei Stufen, dann von Hand.** Zahlungserinnerung frühestens 10 Tage nach Ablauf des Zahlungsziels
(30 Tage ab Zugang), Mahnung nach Ablauf der in der Erinnerung gesetzten Frist (14 Tage ab Zugang).
Ist auch die Frist der Mahnung abgelaufen, gilt die Forderung als „Mahnstufen ausgeschöpft“: Die
Praxis entscheidet selbst (Mahnbescheid, Inkasso oder ausbuchen). Beide Abstände sind
Praxiseinstellungen. Die Regeln liegen als reine Funktion in `domain/mahnwesen.py`.

**Keine Gebühren, keine Zinsen.** Die Beträge sind klein, die Empfänger in Trauer.

**Nur Angehörige.** Institute und Behörden werden nicht automatisch gemahnt, sie erscheinen nur als
überfällig. Je Rechnung lässt sich das Mahnen pausieren (z. B. bei Ratenzahlung).

**Freigabe wie beim Versand, gleicher Weg.** Fällige Mahnschreiben erscheinen in den offenen Posten
und werden gesammelt freigegeben – vorher kurz den Kontoeingang prüfen. Sie sind Versandaufträge mit
`mahnstufe` und nutzen Outbox, Worker, Druckliste und Problemfälle unverändert mit (ADR 0006).
E-Mails gehen am nächsten Werktag um 9 Uhr hinaus, Briefe in die Druckliste; die Frist eines Briefs wird
beim Druck mit dem Drucktag festgelegt. Die Rechnung liegt jeweils als Kopie bei, mit GiroCode.

**Rechnung bleibt unverändert.** Mahnschreiben ändern weder Rechnung noch Auftragsstatus; sie werden
am Versandauftrag archiviert. Zahlung, Storno, Ausbuchen oder Pause brechen noch nicht versendete
Mahnschreiben ab.

**Ausbuchen** ist ein eigener Status (`ausgebucht`) für Rechnung und Auftrag, mit Pflichtgrund. Zahlt
doch noch jemand, wird die Zahlung normal erfasst.

## Konsequenzen
- Kein zweiter Versandweg: Mahnungen erben Wiederholungen, „höchstens einmal“ und Archiv.
- Der Mahnstand wird aus den versendeten Mahnschreiben berechnet, nicht gespeichert.
- Weitere Stufen (z. B. „letzte Mahnung“) wären eine Erweiterung von `Mahnstufe` und der Texte.

## Nachtrag: E-Mails am nächsten Werktag (November 2026)
Ursprünglich gingen Mahnschreiben per E-Mail sofort nach der Freigabe hinaus. Jetzt werden sie für
den nächsten Werktag, 9 Uhr, geplant (`domain/versandtermin.py`, `mahnversandtermin`) – nie noch am
selben Tag. Zahlungen werden von Hand erfasst und hinken oft einen Tag hinterher; wer am Morgen
den Eingang verbucht, bricht das geplante Schreiben automatisch ab. Außerdem bekommen Angehörige
keine Erinnerung am Abend oder Wochenende. Die Frist im Text zählt ab dem geplanten Versandtag. Ein
„sofort senden“ gibt es bewusst nicht.

## Nachtrag: Pause nur mit Wiedervorlage (November 2026)
Eine Mahnpause ohne Termin geriet leicht in Vergessenheit: Der Fall war weder im Mahnwesen noch
sonst irgendwo sichtbar. Pausieren verlangt deshalb ein Wiedervorlage-Datum (optional mit Notiz);
es wird als Wiedervorlage am Auftrag gesetzt. Ist sie fällig, erscheint der Fall in der Übersicht.
Fortsetzen lässt die Wiedervorlage stehen – sie wird wie jede andere erledigt. Ältere Pausen ohne
Datum (etwa aus dem Umstieg) zeigt die Übersicht unter „Zu tun“, bis ein Datum gesetzt ist.
