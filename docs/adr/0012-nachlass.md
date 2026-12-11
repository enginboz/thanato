# 0012 – Rechnung an den Nachlass über das Nachlassgericht

**Status:** angenommen

## Kontext
Manchmal sind weder Bestattungsinstitut noch Angehörige bekannt, auch nicht über eine Auskunftsstelle
(ADR 0010). Dann bleibt das Nachlassgericht: Es teilt die Erben mit, verlangt dafür aber einen
Nachweis des berechtigten Interesses – in der Praxis die Rechnung. Eine einheitliche Adressierung
oder einen Standardtext gab es bisher nicht. Viele Gerichte stellen die E-Mail auf den geschützten
elektronischen Verkehr um, und sie antworten oft erst nach Monaten.

## Entscheidung
- Eigener Rechnungsempfänger **„Nachlass (Erben unbekannt)“** (`EmpfaengerArt.NACHLASS`). Dafür wird
  das Nachlassgericht als beteiligte Behörde eingetragen und im Auftrag als Zustellstelle gewählt
  (`empfaenger_behoerde_id`, wie bei „Behörde“).
- **Anschrift:** Schuldner ist der Nachlass, zugestellt wird an das Gericht –
  „Nachlass Vorname Nachname (Erben unbekannt)“, darunter „c/o <Gericht>“ und dessen Anschrift.
- **Immer per Post** über die Druckliste, auch wenn das Gericht eine E-Mail-Adresse hat. Das
  Begleitschreiben trägt einen sichtbaren Betreff („Nachlass …, geb. … – Bitte um Mitteilung der
  Erben“), nennt Tag der Leichenschau, Geburtsdatum und letzte Wohnanschrift und bittet um Namen und
  Anschriften der Erben, ersatzweise um Weiterleitung an Erben oder Nachlasspfleger. Das PDF lässt
  sich zusätzlich über das Portal für den geschützten Verkehr hochladen.
- **Keine Mahnungen.** Mit dem Versand entsteht eine Wiedervorlage nach **drei Monaten** („Antwort
  von <Gericht> zu den Erben abwarten“); bis dahin ist der Fall in der Übersicht zurückgestellt
  (ADR 0011).
- **Erben bekannt:** Sie werden als Angehörige eingetragen; „An die Erben umstellen“ storniert die
  Rechnung und stellt die Angehörigen als Empfänger ein (derselbe Ablauf wie „An Angehörige
  umstellen“ bei Instituten). Die Wiedervorlage wird dabei erledigt.

Die Regeln (Anschrift, Text, Frist) stehen in `domain/nachlass.py`.

## Konsequenzen
- Die Rechnung an den Nachlass ist eine echte Rechnung mit eigener Nummer; die Neuausstellung an die
  Erben bekommt die nächste Version (LS-…-2).
- Ein Aktenzeichen des Gerichts ist nicht vorgesehen – es gibt in der Regel noch keines.
