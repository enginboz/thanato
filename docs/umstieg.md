# Umstieg von der Altanwendung

Die Daten der Altanwendung (Flask, PostgreSQL) werden einmalig in einen leeren Mandanten
übernommen. Der Befehl `thanato altdaten-importieren` liest die alte Datenbank nur lesend, hat einen
Probelauf mit Bericht und schreibt im echten Lauf alles in einer einzigen Transaktion. Echte Daten
verlassen dabei den Server nicht; getestet wird gegen ein nachgebautes Altschema mit erfundenen
Daten.

## Ablauf

1. Praxisdaten (inkl. aktueller Bankverbindung) und SMTP im neuen Mandanten eintragen – die
   Praxisdaten fließen in die Schnappschüsse übernommener Rechnungen.
2. Probelauf, Bericht prüfen (Anzahlen und Summen je Status müssen mit der Altanwendung
   übereinstimmen).
3. Altanwendung einfrieren (keine Änderungen mehr), echter Import.
4. Nacharbeiten in Thanato (siehe unten), danach nur noch Thanato.

## Durchführung auf dem Server

Die Altdatenbank wird als Kopie in den Postgres-Container von Thanato eingespielt – die laufende
Altanwendung bleibt unberührt, der Import erreicht die Kopie im Compose-Netz. Die Rechnungs-PDFs
werden schreibgeschützt eingebunden.

```bash
cd ~/thanato
sudo -u postgres pg_dump --format=custom lsb_db > /tmp/lsb.dump          # nur lesend
docker compose exec -T db createdb -U postgres lsb_alt
docker compose exec -T db pg_restore -U postgres -d lsb_alt --no-owner --no-privileges < /tmp/lsb.dump
rm /tmp/lsb.dump

( set -a; . ./.env; set +a
  docker compose run --rm -v <instance-Ordner der Altanwendung>:/alt:ro \
    -e THANATO_ALT_DATABASE_URL="postgresql://postgres:$POSTGRES_ADMIN_PASSWORD@db:5432/lsb_alt" \
    app thanato altdaten-importieren --mandant <ID> --pdf-basis /alt )   # Probelauf
# … und nach Prüfung des Berichts derselbe Aufruf mit --ausfuehren
```

Danach die Kopie löschen: `docker compose exec -T db dropdb -U postgres lsb_alt`.

## Regeln

### Stammdaten

| Alt | Thanato |
|---|---|
| Bestattungsinstitut, *nicht anschreibbar* | Institut „nimmt keine Rechnungen an“ |
| Bestattungsinstitut, anschreibbar, Modus *Institut* | Institut „direkt“ |
| Bestattungsinstitut, anschreibbar, Modus *Institut mit Weiterleitung* | Institut „mit Vermerk“ (Standardvermerk) |
| Bestattungsinstitut, anschreibbar, Modus *Angehörige* | Institut „mit Vermerk“; im Bericht aufgeführt (Thanato kennt „Anschrift Angehörige, Zustellung Institut“ nicht) |
| Behörde, Name „Nachname, Vorname“ oder mit „Betreuung“ – ohne Behördenbegriffe wie Bezirk, Gemeinde, Polizei | Betreuung (Vor- und Nachname getrennt, Anrede leer); der Probelauf zeigt die Zuordnung |
| übrige Behörden | Behörde |

Namen und Adressen werden von überzähligen Leerzeichen befreit. Inaktive bleiben inaktiv.

### Aufträge

- Auftragsnummer, Datum, Uhrzeit, Bemerkung und besondere Umstände („Mehraufwand“) unverändert;
  neue Aufträge erhalten danach die nächste freie Nummer.
- Verstorbene Person aus dem Patienten; Meldeadresse „wie Einsatzort“, wenn beide Adressen
  gleich sind, sonst „abweichend“.
- Fahrstrecke aus der gespeicherten Entfernung des Einsatzorts (sonst leer).
- Verknüpfte Behörden werden zu **beteiligten Stellen**.
- Angehörige mit allen Angaben, die Anrede aus dem gespeicherten Geschlecht (weiblich → Frau,
  männlich → Herr, sonst leer); die markierte Rechnungsempfängerin bleibt markiert. Einträge ohne
  Namen (bisher mit dem Familiennamen der verstorbenen Person adressiert) heißen „Familie
  <Nachname der verstorbenen Person>“ – so lauten Anschrift und Anrede („Guten Tag Familie …“).
- Der Rechnungsempfänger folgt der alten **Kostenstelle**: Angehörige → die markierte bzw. erste
  Angehörige, Bestattungsinstitut → das Institut, Behörde → die gewählte bzw. erste beteiligte
  Stelle, unbekannt → automatisch.
- Der alte Verlauf wird übernommen (Datum ohne Uhrzeit, Reihenfolge bleibt), dazu ein Ereignis
  „Aus der Altanwendung übernommen“. Dateianlagen bleiben in der Altanwendung und sind im Verlauf
  vermerkt.

### Rechnungen

Je Auftrag genau eine **gültige Rechnung** mit der gedruckten Nummer `LS-xxxx`: die bezahlte, sonst
die letzte nicht stornierte. Sie wird nicht neu berechnet – übernommen werden Betrag,
Rechnungsdatum, Versanddatum und das **Original-PDF** (Kennung `Altanwendung`, keine Positionen).

| Alt | Thanato |
|---|---|
| bezahlt | bezahlt; Zahlungsdatum aus dem Verlauf („Zahlungseingang quittiert … am …“), sonst Datum der letzten Änderung |
| versendet | versendet; Versandweg aus dem Verlauf (Post/E-Mail) |
| erstellt, nie versendet | wird nicht übernommen – eine nie versendete Rechnung wurde nie ausgestellt |
| storniert bzw. durch eine neuere Version ersetzt, **versendet** | storniert, Nummer `LS-xxxx-<alte Version>` |
| storniert, nie versendet | wird nicht übernommen |
| „Mahnung“ (eigene Rechnung in der Altanwendung) | versendete Mahnung (Stufe 2) zur gültigen Rechnung, mit Original-PDF |

### Status

| Alt | Thanato |
|---|---|
| erledigt (bezahlt) | bezahlt |
| versendet | versendet |
| wartend mit versendeter Rechnung | versendet **+ Mahnpause + Wiedervorlage** (altes Fälligkeitsdatum) |
| wartend ohne versendete Rechnung | erfasst + Wiedervorlage |
| offen (ohne Rechnung) | erfasst |

Rechnungen an Behörden und Betreuungen erhalten zusätzlich die Mahnpause (sie werden ohnehin nicht
automatisch gemahnt; die Pause macht die Absicht sichtbar).

## Nacharbeiten nach dem Import

- Institute mit besonderen Wünschen einstellen (eigener Vermerk, Bemerkung).
- Anrede der Betreuungen eintragen.
- Notizen an die übernommenen Wiedervorlagen schreiben; Aufträge ohne Datum, die warten, mit
  Wiedervorlage versehen.
