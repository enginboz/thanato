# 0006 – Versand über Outbox, Worker und geplante Termine

**Status:** angenommen

## Kontext
Rechnungen gehen an Angehörige in einer schweren Zeit. Eine doppelt verschickte Rechnung ist
schlimmer als eine verspätete. Gleichzeitig soll nicht sofort versendet werden: aus Pietät und weil
die Verwaltung der Bestattungsinstitute oft erst nach einigen Tagen von einem Fall erfährt. Die
Altanwendung versendete synchron im Web-Request; hing der Mailserver (Proton Mail Bridge), liefen
Requests in Timeouts.

## Entscheidung

**Freigabe statt Sofortversand.** Wer eine Rechnung freigibt, legt in *einer* Transaktion die
Rechnung (falls noch nicht vorhanden) und einen `Versandauftrag` an. Rechnungsdatum ist der geplante
Versandtag. Verschickt wird genau, was freigegeben wurde – auch Mailtext bzw. Begleitschreiben
werden bei der Freigabe gespeichert. Bis zum Versand lässt sich abbrechen.

**Termin:** frühestens nach einer Wartefrist von (standardmäßig) 2 Werktagen ab der Leichenschau,
immer um 9 Uhr, nie am Wochenende oder an Feiertagen im Bundesland der Praxis
(`domain/versandtermin.py`).

**Outbox mit Worker.** E-Mails verschickt ein eigener Prozess (`thanato worker`, zweiter Container
aus demselben Image). Briefe landen ab dem Termin in einer Druckliste (Begleitschreiben + Rechnung
als ein PDF) und werden nach dem Drucken von Hand als versendet erfasst.

**Höchstens einmal senden.** Der Worker arbeitet in drei Phasen: Eintrag sperren und mit Frist als
„in Arbeit“ markieren (Commit) → senden (ohne offene Transaktion) → Ergebnis festhalten (Commit).
Fehler beim Senden werden mit Pausen wiederholt (5 min, 30 min, 2 h, 6 h), danach „fehlgeschlagen“.
Bricht der Prozess zwischen Phase 1 und 3 ab, ist der Ausgang ungewiss: Nach Ablauf der Frist wird
der Versand „unklar“ und **nie automatisch wiederholt** – ein Mensch entscheidet.

**Mandantentrennung im Worker.** Der Worker nutzt dieselbe eingeschränkte Datenbankrolle wie die API.
Damit er fällige Versände aller Praxen findet, gibt es eine Warteschlange `versand_faellig` *ohne*
Row-Level-Security, die nur IDs, Mandant und Zeitpunkte enthält (per Test abgesichert). Alle Inhalte
lädt der Worker anschließend im Kontext des jeweiligen Mandanten.

**Archiv.** Beim Versand wird das tatsächlich versendete PDF unveränderlich an der Rechnung gespeichert.

**SMTP je Praxis, sicherer Standard.** Zugangsdaten liegen pro Mandant in der Datenbank, das Passwort
mit Fernet verschlüsselt (`THANATO_GEHEIMSCHLUESSEL`). Ohne `THANATO_MAILVERSAND=smtp` läuft ein
Fake, der nichts verschickt – in Entwicklung und Demo kann so keine echte Mail hinausgehen.

## Konsequenzen
- Ein hängender Mailserver blockiert die Oberfläche nicht; Versände holen sich nach.
- Ein zusätzlicher Prozess im Betrieb (Worker), mit sauberem Herunterfahren bei SIGTERM.
- Der Auftrag bekommt zwei Status mehr: `freigegeben` und `versendet`. „Überfällig“ bleibt berechnet.
- Briefe erfordern einen manuellen Schritt (drucken, eintüten, erfassen).
