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

**Sofort statt über die Warteschlange.** Anders als Rechnungen und Mahnschreiben (ADR 0006) löst die
Praxis eine Anfrage selbst aus und sieht das Ergebnis direkt; eine versehentlich doppelte Anfrage wäre
harmlos.

**Antwort am Auftrag:** bestätigt – oder nicht beauftragt. Dann geht die Rechnung nach der Regel an
die Angehörigen oder an ein anderes Institut, bei dem auf Wunsch ebenfalls angefragt wird.

## Konsequenzen
- Der Verlauf dokumentiert Anfrage und Antwort; die Wiedervorlage erinnert an ausbleibende Antworten.
- Wechselt am Auftrag das Institut, wird die Beauftragung neu erfragt.
