# Status von Auftrag, Rechnung und Versand

Jeder Statuswechsel eines Auftrags läuft über `domain/status.py`. Alles, was sich aus Datum und
Fristen ergibt (überfällig, Mahnstand), wird berechnet und nie gespeichert.

## Auftrag

```mermaid
stateDiagram-v2
    direction LR
    [*] --> erfasst
    erfasst --> abgerechnet: Rechnung erstellen
    erfasst --> freigegeben: freigeben
    abgerechnet --> freigegeben: freigeben
    freigegeben --> versendet: versendet
    abgerechnet --> versendet: selbst verschickt
    versendet --> bezahlt: Zahlung
    abgerechnet --> bezahlt: Zahlung
    versendet --> ausgebucht: Ausbuchen
    ausgebucht --> bezahlt: Zahlung
    freigegeben --> abgerechnet: Versand abbrechen
    freigegeben --> erfasst: abbrechen und verwerfen
    abgerechnet --> erfasst: Storno
    versendet --> erfasst: Storno
```

| Status | Bedeutung | Typischer nächster Schritt |
|---|---|---|
| **erfasst** | Leichenschau eingetragen, noch keine gültige Rechnung. Auch nach einem Storno. | Rechnung freigeben |
| **abgerechnet** | Rechnung erstellt, aber noch nicht versendet (z. B. zur Vorschau oder zum Selbstversand). | freigeben oder „Selbst verschickt …“ |
| **freigegeben** | Versand geplant: E-Mail wartet auf ihren Termin, Brief liegt in der Druckliste. | Worker versendet bzw. Brief drucken |
| **versendet** | Rechnung ist beim Empfänger, die Zahlung steht aus. Taucht in den offenen Posten auf. | Zahlung erfassen, mahnen |
| **bezahlt** | Zahlung eingegangen. Endzustand. | – |
| **ausgebucht** | Forderung uneinbringlich (mit Grund). Eine spätere Zahlung lässt sich noch erfassen. | – |

Wird der Versand abgebrochen, geht der Auftrag zurück: nach **abgerechnet**, wenn die Rechnung
schon vorher da war, sonst nach **erfasst**, und die nie versendete Rechnung wird verworfen.
Ein Storno aus *abgerechnet* oder *versendet* führt ebenfalls zurück nach **erfasst**.

## Rechnung

| Status | Bedeutung |
|---|---|
| **offen** | Gültige Rechnung, noch nicht bezahlt (versendet oder nicht). |
| **bezahlt** | Zahlung erfasst (`bezahlt_am`). |
| **storniert** | Ungültig, mit Grund. Die Neuausstellung bekommt eine neue Version: `LS-0042` → `LS-0042-2`. |
| **ausgebucht** | Uneinbringlich, mit Grund. |

Rechnungen sind unveränderlich. Pro Auftrag gibt es höchstens eine nicht stornierte Rechnung.

## Berechnet, nicht gespeichert

| Angabe | Regel |
|---|---|
| **überfällig** | 30 Tage nach Zugang; Zugang = Versandtag, bei Post + 3 Tage. |
| **Mahnstand** | *nicht gemahnt* → **Zahlungserinnerung** (frühestens 10 Tage nach dem Zahlungsziel) → **Mahnung** (nach Ablauf der neuen Frist, 14 Tage ab Zugang) → *Mahnstufen ausgeschöpft* (Praxis entscheidet von Hand). Nur bei Angehörigen; abschaltbar per **Mahnpause**. |

Die Abstände sind Praxiseinstellungen. Mahnschreiben ändern weder Rechnung noch Auftragsstatus
(ADR 0007).

## Wiedervorlage

Kein Status, sondern ein Datum mit Notiz am Auftrag: „hier muss ich mich wieder kümmern“, z. B.
Angehörige beim Nachlassgericht erfragen oder beim Amt nach dem Stand einer Zahlung fragen. Sie
passt zu jedem Status und löst keinen Versand aus (ADR 0008).

| Angabe | Regel |
|---|---|
| **fällig** | ab dem Tag der Wiedervorlage. Fällige stehen in der Übersicht unter „Zu tun“; der Filter „Wiedervorlage“ zeigt alle, früheste zuerst. |
| **künftig** | stellt den Auftrag in der Übersicht zurück: Vervollständigen, Nachfassen und ausgeschöpfte Mahnstufen stehen bis dahin nur „im Blick“ (ADR 0011). |
| **erledigt** | mit Ergebnis im Verlauf, auf Wunsch gleich mit neuem Termin. Ein Zahlungseingang erledigt sie automatisch. |

Mahnpause und Wiedervorlage sind getrennte Schalter: Die Mahnpause hält das Mahnwesen an, die
Wiedervorlage erinnert die Praxis.

## Versandauftrag

Jede Rechnung, Zahlungserinnerung und Mahnung geht als Versandauftrag über die Outbox (ADR 0006).

| Status | Bedeutung |
|---|---|
| **geplant** | Wartet auf den Termin (E-Mail) bzw. auf den Druck (Brief). |
| **in_arbeit** | Der Worker verschickt gerade. |
| **gesendet** | Verschickt bzw. als versendet erfasst; das PDF ist archiviert. |
| **fehlgeschlagen** | Auch nach allen automatischen Wiederholungen gescheitert (bis dahin bleibt er *geplant*). Lässt sich von Hand erneut versuchen. |
| **unklar** | Versand begonnen, Ausgang ungewiss. Wird nie automatisch wiederholt, sondern als Problemfall angezeigt. |
| **abgebrochen** | Von Hand abgebrochen oder durch Zahlung, Storno, Ausbuchen bzw. Mahnpause hinfällig. |
