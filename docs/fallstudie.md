# Fallstudie: Thanato

**Eine Fachanwendung für die Abrechnung ärztlicher Leichenschauen – von der Altanwendung zum
produktiven, mandantenfähigen System.**

| | |
|---|---|
| **Rolle** | Fachliche Analyse, Architektur, Entwicklung, Betrieb |
| **Stack** | Python 3.12 · FastAPI · SQLAlchemy 2 · PostgreSQL (Row-Level-Security) · React · TypeScript · TanStack Query · Typst · Docker |
| **Umfang** | ca. 9.000 Zeilen Backend, 6.000 Zeilen Frontend, über 330 automatisierte Tests, 10 Architekturentscheidungen (ADRs) |
| **Betrieb** | seit November 2026 produktiv auf einem Raspberry Pi (arm64), Altanwendung abgelöst |
| **Lizenz** | AGPL-3.0 |

## Das Problem

Nach jeder Leichenschau stellt die Ärztin oder der Arzt eine Rechnung nach der Gebührenordnung für
Ärzte (GOÄ). Das klingt nach einer Formularaufgabe, ist aber voller Fallstricke:

- **Die Gebühr hängt von vielen Faktoren ab:** Grundgebühr, Zuschläge für Nacht, Wochenende und
  Feiertage (je Bundesland), Wegegeld oder Reiseentschädigung je nach Entfernung – mit genau
  definierten Grenzen. Ein Fehler kostet Geld oder Vertrauen.
- **Der richtige Empfänger ist nicht offensichtlich.** Manche Bestattungsinstitute übernehmen die
  Rechnung, andere wollen sie nur weiterleiten, wieder andere nehmen keine an. Dann zahlen die
  Angehörigen – oder ein Amt, eine Betreuerin, ein Nachlassgericht.
- **Die Empfänger sind in Trauer.** Eine doppelt verschickte Rechnung oder eine schroffe Mahnung
  wiegt hier schwerer als in fast jeder anderen Branche.
- **Es geht um Gesundheitsdaten** (Art. 9 DSGVO). Ein vergessener Filter in einer Abfrage wäre ein
  meldepflichtiger Datenschutzvorfall.

Bisher lief das über eine selbstgebaute Flask-Anwendung. Sie funktionierte, war aber an ihre
Grenzen gekommen: Der Versand lief synchron im Web-Request und hing, wenn der Mailserver nicht
antwortete; das Modell für Rechnungsempfänger („anschreibbar“ plus „Modus“) war schwer zu
durchschauen; Praxisdaten standen in Umgebungsvariablen, ein zweiter Mandant war nicht
vorgesehen.

## Das Ziel

Ein System, das den ganzen Ablauf abbildet – **erfassen, abrechnen, freigeben, versenden, Zahlung
zuordnen, nachfassen** – und dabei drei Eigenschaften hat, die sich nicht nachträglich einbauen
lassen:

1. **Korrekt:** Gebühren als nachprüfbarer Fachkern, Rechnungen unveränderlich.
2. **Behutsam:** Nichts geht ohne Freigabe hinaus, nichts doppelt, nichts zur Unzeit.
3. **Sicher:** Mandantentrennung in der Datenbank selbst, nicht nur im Anwendungscode.

## Vorgehen

**Fachlich zuerst.** Jeder Ablauf wurde besprochen, bevor er gebaut wurde – oft mit konkreten
Fällen aus der Praxis: Was passiert, wenn das Institut die Rechnung nicht annimmt? Wenn die
Angehörigen erst über das Nachlassgericht zu finden sind? Wenn jemand nach einem Storno auf die
alte Rechnungsnummer überweist? Die Antworten stehen als Architecture Decision Records im Repository
([docs/adr](adr/)) – mit Kontext, Entscheidung und den bewusst in Kauf genommenen Folgen.

**In Stufen, jede produktiv nutzbar.** Fundament und Login → Aufträge und GOÄ → Versand →
offene Posten → Mahnwesen → Betrieb und Umstieg → Zahlungen und Buchhaltung → Anfragen an Institute
und Anlagen ([Roadmap](roadmap.md)). Ab dem Umstieg lief jede Stufe am Tag ihrer Fertigstellung im
echten Betrieb.

## Ausgewählte Entscheidungen

### Mandantentrennung per Row-Level-Security
Jede fachliche Tabelle trägt eine `mandant_id`, PostgreSQL erzwingt die Trennung per `FORCE ROW
LEVEL SECURITY`. Die Anwendung setzt den Mandanten transaktionslokal; ohne ihn liefert die Datenbank
keine Zeile (*fail closed*). Weil Fremdschlüssel an RLS vorbei geprüft werden, enthalten auch alle
Verweise die `mandant_id`. Die App verweigert den Start mit einer Datenbankrolle, die RLS umgehen
könnte. ([ADR 0002](adr/0002-mandantentrennung-rls.md))

### Ein Fachkern ohne Framework
GOÄ-Berechnung, Statusübergänge, Fristen, Mahnstufen, Zuordnung von Kontoauszügen: alles reine
Funktionen in `domain/`, ohne Datenbank und ohne FastAPI. Das macht sie mit Grenzfall- und
Property-Tests (hypothesis) gründlich prüfbar. Die Abläufe in `anwendung/` verbinden Fachkern und
Datenbank, committen aber nie selbst – das tut allein die API-Schicht.
([ADR 0001](adr/0001-fachlicher-kern.md))

### Unveränderliche Rechnungen
Eine Rechnung speichert ihre Positionen und einen Schnappschuss von Empfänger und Praxisdaten. Ändert
sich später eine Adresse, bleibt die Rechnung, wie sie verschickt wurde; Korrekturen laufen über
Storno und Neuausstellung. Das PDF ist archivtaugliches PDF/A, erzeugt mit Typst aus fertig
formatierten Daten. ([ADR 0005](adr/0005-gebuehrenberechnung.md))

### Höchstens einmal, nie zur Unzeit
Freigegebene Rechnungen landen in einer Outbox. Ein Worker verschickt sie frühestens nach einer
Wartefrist in Werktagen – aus Pietät, und weil Institute oft erst nach einigen Tagen von einem Fall
erfahren –, immer um 9 Uhr, nie am Wochenende oder Feiertag. Lieber verspätet als doppelt: Ein
Versand, dessen Ausgang unklar ist, wird nicht automatisch wiederholt, sondern zur Prüfung
vorgelegt. Dasselbe Muster trägt Mahnschreiben, Buchungen in der Buchhaltung und Anfragen an
Institute. ([ADR 0006](adr/0006-versand-outbox.md))

### Mahnwesen mit Augenmaß
Welche Stufe fällig ist – Zahlungserinnerung oder Mahnung –, wird aus Versanddatum und Fristen
berechnet, nie gespeichert. Hinaus geht ein Schreiben nur nach Freigabe, nur an Angehörige, ohne
Gebühren. Behörden und Betreuungen werden grundsätzlich nicht
automatisch gemahnt. Die Texte hat die Praxis selbst gegengelesen.
([ADR 0007](adr/0007-mahnwesen.md))

### Zahlungen aus dem Kontoauszug
Die CSV-Datei der Bank wird eingelesen, aber nie gespeichert. Rechnungsnummern werden auch in
krummen Schreibweisen erkannt (`LS 869`, `NR. LS-1352 … NR. LS-1370`, eine alte Nummer nach
Storno), Sammelzahlungen mehreren Rechnungen zugeordnet, bereits übernommene Umsätze am
Fingerabdruck erkannt. Jede Zahlung wird anschließend optional in die Buchhaltung (Actual Budget)
gebucht – aufgeteilt auf Rücklagen-Kategorien, idempotent über eine Warteschlange.
([ADR 0009](adr/0009-zahlungen.md))

### Ende-zu-Ende typisiert
Pydantic-Modelle → OpenAPI-Schema → generierter TypeScript-Client. Läuft das Schema auseinander,
schlägt die CI fehl. Im Frontend steckt Logik, die Tests braucht, in `lib/` statt in Komponenten.

## Der Umstieg

Der heikelste Moment eines solchen Projekts ist nicht der erste Commit, sondern der Tag, an dem die
alte Anwendung abgeschaltet wird. Deshalb gab es dafür einen eigenen, getesteten Importer:

- **Regeln vorher festgelegt und dokumentiert** ([Umstieg](umstieg.md)) – z. B. wie das alte Feld
  „anschreibbar“ und der „Modus“ eines Instituts auf das neue, klarere Modell abgebildet werden,
  oder woran Betreuer/innen unter den alten „Behörden“ zu erkennen sind.
- **Probelauf mit Bericht**, dann der echte Lauf **in einer einzigen Transaktion**.
- **Getestet gegen ein nachgebautes Altschema mit erfundenen Daten** – echte Daten verlassen den
  Server nie.
- **Abgleich:** Anzahl und Summen je Status stimmten nach dem Import auf den Cent mit der
  Altanwendung überein. Die Altanwendung wurde danach gestoppt und vollständig archiviert.

## Betrieb

Thanato läuft als ein Container für API und Frontend plus Worker und PostgreSQL auf einem Raspberry
Pi. Die CI baut ein Multi-Arch-Image (amd64 + arm64); ein Update ist `docker compose pull && up`.

- **Erreichbar nur im Heimnetz und über VPN**, per HTTPS hinter nginx.
- **Nächtliche, verschlüsselte Sicherung** mit Borg, zusätzlich **außer Haus** bei einem
  Speicherdienst in der EU – mit einem Schlüssel, der dort nur anhängen darf: Selbst wer den Server
  übernimmt, kann die Sicherungen nicht löschen. Bleibt eine Sicherung aus, meldet sich der Dienst.
- **Nachvollziehbar:** Jeder Statusübergang steht im Verlauf des Auftrags – wer hat wann was
  getan. Schlägt die Sicherung fehl, kommt eine Mail.

## Qualität und Datenschutz

- **Über 330 Tests**, Backend-Tests gegen ein echtes PostgreSQL – inklusive Tests, die belegen, dass
  ein Mandant die Daten eines anderen nicht sieht.
- **CI:** Secret-Scan, ruff, mypy (strict), pytest, oxlint, TypeScript, Vitest.
- **Nur erfundene Daten im Repository** – auch die Testfälle für Kontoauszug und Import sind
  erfunden, die Git-Historie wurde vor der Veröffentlichung darauf geprüft und bereinigt.
- **Zeit ist Fachlogik:** „Heute“ ist immer der Kalendertag in deutscher Zeit, auch wenn der
  Server in UTC läuft – ein Fehler, den ein Test zur Unzeit (23 Uhr, kurz nach der Zeitumstellung)
  aufgedeckt hat.

## Arbeitsweise mit KI

Entwickelt habe ich Thanato im Pair-Programming mit einem KI-Assistenten (Claude Code). Die
Aufteilung war klar: Fachliche Abläufe, Prioritäten und jede Entscheidung mit Folgen für die
Praxis lagen bei mir; der Assistent hat Optionen mit Empfehlung vorgelegt, umgesetzt, getestet und
dokumentiert. Was das in der Praxis bedeutet hat:

- **Besprechen vor Bauen:** Jeder Ablauf wurde erst fachlich durchgesprochen, die Ergebnisse stehen
  als ADRs im Repository.
- **Code-Review durch mich:** Ich habe den Code gelesen und an mehreren Stellen Änderungen
  vorgeschlagen, die dann eingearbeitet wurden. Generierter Code ist kein Selbstläufer, sondern ein
  Entwurf, für den ich die Verantwortung übernehme.
- **Harte Leitplanken:** Tests vor jedem Commit, kleine thematische Commits, Push nur nach meiner
  Freigabe, echte Patientendaten nie außerhalb des Servers.
- **Prüfbar statt glaubwürdig:** Typisierung bis ins Frontend, strikte Linter und Tests gegen die
  echte Datenbank machen Fehler sichtbar – egal, wer den Code geschrieben hat.

## Was ich mitnehme

- **Die schwierigen Fragen sind fachlich.** Die meiste Zeit floss nicht in Code, sondern in die
  Frage, was in einem Sonderfall richtig ist – und darin, das so festzuhalten, dass es in einem
  Jahr noch nachvollziehbar ist.
- **Sicherheit gehört in die unterste Schicht.** Row-Level-Security, unveränderliche Rechnungen und
  „höchstens einmal“ sind Eigenschaften des Systems, nicht Disziplin im Anwendungscode.
- **Ein Umstieg ist ein eigenes Projekt** – mit Regeln, Probelauf und einem Abgleich, der aufgeht.

## Wie es weitergeht

Als Nächstes stehen KI-Komponenten auf der [Roadmap](roadmap.md): Aufträge aus einem Foto der
Todesbescheinigung erfassen – mit einer Eval-Suite, die die Genauigkeit messbar macht –, ein
KI-gestützter Zahlungsabgleich und ein MCP-Server, über den ein Assistent Fragen zu offenen Posten
beantworten kann.
