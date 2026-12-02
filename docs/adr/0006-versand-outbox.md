# 0006 – Versand über Outbox, Worker und geplante Termine

**Status:** angenommen

## Kontext
Rechnungen gehen an Angehörige in einer schweren Zeit. Eine doppelt verschickte Rechnung ist
schlimmer als eine verspätete. Gleichzeitig soll nicht sofort versendet werden: aus Pietät und weil
die Verwaltung der Bestattungsinstitute oft erst nach einigen Tagen von einem Fall erfährt. Die
Altanwendung versendete synchron im Web-Request; hing der Mailserver (Proton Mail Bridge), liefen
Requests in Timeouts.

## Entscheidung

**Freigabe statt Sofortversand.** Wer eine Rechnung freigibt, legt einen `Versandauftrag` an;
Rechnungsnummer, Mailtext bzw. Begleitschreiben stehen ab diesem Moment fest. Bis zum Versand lässt
sich abbrechen.

- **E-Mail:** Die Rechnung entsteht bei der Freigabe, Rechnungsdatum ist der geplante Versandtag.
- **Brief:** Ohne Wartefrist sofort in die Druckliste – wann gedruckt wird, hängt am Zugang zum
  Drucker. Die Rechnung entsteht erst beim ersten Druck, Rechnungsdatum ist der Drucktag. Ein
  erneuter Druck erzeugt keine neue Rechnung. Der erste Druck wird festgehalten (`gedruckt_am`);
  erst danach lässt sich der Brief als versendet erfassen.

**Abbrechen.** Eine Rechnung, die bei der Freigabe (oder beim Druck) entstanden und nie hinausgegangen
ist, wird *verworfen* (gelöscht), der Auftrag ist wieder „erfasst“ und die Nummer wieder frei. Sie
hat das Haus nie verlassen, ein Storno wäre nur Rauschen. War die Rechnung schon vorher vorhanden
(etwa beim zweiten Versuch nach einem Fehlschlag), bleibt sie bestehen.

**Termin (E-Mail):** frühestens nach einer Wartefrist von (standardmäßig) 2 Werktagen ab der Leichenschau,
immer um 9 Uhr, nie am Wochenende oder an Feiertagen im Bundesland der Praxis
(`domain/versandtermin.py`).

**Selbst verschickt.** Manchmal geht eine Rechnung außerhalb von Thanato hinaus, etwa mit einer
eigenen Mail an eine Sachbearbeiterin. Eine schon erstellte Rechnung lässt sich deshalb als selbst
verschickt erfassen (Tag, Weg, Notiz). Das legt keinen Versandauftrag an und löst nie eine Mail aus;
Versandtag und PDF stehen an der Rechnung, das Zahlungsziel läuft ab diesem Tag.

**Outbox mit Worker.** E-Mails verschickt ein eigener Prozess (`thanato worker`, zweiter Container
aus demselben Image). Briefe (Begleitschreiben + Rechnung als ein PDF) werden aus der Druckliste
gedruckt und danach von Hand als versendet erfasst.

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
