# 0010 – Anfragen an Institute zur Beauftragung

**Status:** angenommen

## Kontext
Bei der Leichenschau nennen die Angehörigen oft das Bestattungsinstitut, das sie beauftragen wollen.
Ob es tatsächlich beauftragt wurde, steht damit nicht fest. Manche Institute möchten deshalb, dass
die Praxis die Beauftragung vor der Rechnung bestätigen lässt; in unsicheren Fällen fragt die Praxis
ohnehin nach. Die Altanwendung hatte dafür einen eigenen Status mit Frist.

## Entscheidung

**Stand der Beauftragung am Auftrag** (`nicht_erfragen`, `offen`, `angefragt`, `bestaetigt`) statt
eines weiteren Auftragsstatus – die Statusmaschine bleibt unberührt. Institute können
„Beauftragung immer erfragen“ tragen; der Haken am Auftrag ist dann vorbelegt, sonst setzt ihn die
Praxis bei Bedarf.

**Keine Rechnung an das Institut, solange nicht bestätigt.** Erstellen und Freigabe prüfen das
(`domain/anfrage.py`); geht die Rechnung an die Angehörigen, spielt die Beauftragung keine Rolle.

**Eine Mail je Institut**, mit allen ausgewählten Fällen als Tabelle (HTML mit Textfassung). Ein Fall
wird frühestens nach einer Wartezeit in Werktagen vorgeschlagen, weil Institute oft erst nach ein paar
Tagen davon erfahren. Danach wartet jeder Fall mit einer **Wiedervorlage** (ADR 0008) auf die
Antwort – kein eigener Wartezustand. Wartezeit und Frist sind Praxiseinstellungen.

**Automatisch geplant.** Sobald „Beauftragung erfragen“ gesetzt ist, plant Thanato die Anfrage für
den Tag, ab dem der Fall anfragbar ist, um 9 Uhr an einem Werktag – dieselbe Regel wie beim
Rechnungsversand. Der Worker bündelt jeden Morgen alle fälligen Fälle eines Instituts zu einer Mail.
Antwort vorher, Haken entfernt oder Institut gewechselt: Die Planung wird angepasst. Die Automatik
ist eine Praxiseinstellung; von Hand lässt sich jederzeit vorher senden.

**Höchstens einmal – mit bewusster Lücke.** Die Fälle werden vor dem Versand als „angefragt“
markiert; scheitert der Versand, wird zurückgesetzt und später erneut versucht. Stürzt der Worker
genau während des Versands ab, gilt ein Fall als angefragt, ohne dass die Mail sicher hinaus ist.
Anders als bei Rechnungen (Zustand „unklar“, ADR 0006) ist das hier vertretbar: Die Wiedervorlage
erinnert ohnehin, und eine verlorene Anfrage schadet nicht.

**Bestätigungen gesammelt (Dezember 2026):** Eine Antwort-Mail bestätigt oft mehrere Fälle. Unter
„Anfragen“ sind deshalb alle angefragten Fälle eines Instituts vorausgewählt; nicht bestätigte werden
abgewählt, der Rest mit einer gemeinsamen Notiz als bestätigt erfasst. Abgewählt heißt „noch keine
Antwort“, nicht „nicht beauftragt“. Nur angefragte Fälle desselben Instituts – sonst wird nichts
erfasst.

**Antwort am Auftrag:** bestätigt – oder nicht beauftragt. Dann geht die Rechnung nach der Regel an
die Angehörigen oder an ein anderes Institut, bei dem auf Wunsch ebenfalls angefragt wird.

**Institut erfragen (Dezember 2026):** Sind weder Institut noch erreichbare Angehörige bekannt, gibt
eine Auskunftsstelle Auskunft, welches Institut beauftragt wurde – etwa die Städtischen Friedhöfe
München. Behörden lassen sich dafür als Auskunftsstelle kennzeichnen. Am Auftrag geht die Anfrage nach
Vorschau sofort hinaus (selten, bewusst von Hand, keine Automatik); danach wartet der Auftrag mit
Wiedervorlage (Antwortfrist wie bei Instituten). Ein genanntes Institut wird eingetragen und gilt als
beauftragt – eine zweite Anfrage dort entfällt. Ohne Auskunft taucht der Auftrag in der Übersicht
wieder unter „Aufträge vervollständigen“ auf. Regeln und Text: `domain/ermittlung.py`.

## Konsequenzen
- Der Verlauf dokumentiert Anfrage und Antwort; die Wiedervorlage erinnert an ausbleibende Antworten.
- Wechselt am Auftrag das Institut, wird die Beauftragung neu erfragt.
