# Roadmap

Jede Stufe ist für sich benutzbar und wird direkt produktiv ausgerollt.

| Stufe | Inhalt | Status |
|---|---|---|
| 0 | Fundament: Login, Mandanten, Praxisdaten, CI, Deployment | ✅ |
| 1 | Aufträge mit Angehörigen erfassen, Institute & Behörden, Empfänger, automatische Fahrstrecke, GOÄ-Berechnung (versionierte Gebührenordnung), Rechnungs-PDF (PDF/A), Storno, „bezahlt“ markieren | ✅ |
| 2a | Versand: Freigabe mit geplantem Termin (Werktage, 9 Uhr), E-Mail über Outbox und Worker, Post mit Begleitschreiben, Archiv, SMTP je Praxis | ✅ |
| 2b | Offene Posten: offen / überfällig (30 Tage nach Zugang, Post +3 Tage), Zahlung aus der Liste, Hinweis in der Auftragsliste | ✅ |
| 2c | Mahnwesen: Zahlungserinnerung und Mahnung mit Freigabe (E-Mail am nächsten Werktag, Brief über Druckliste), nur Angehörige, ohne Gebühren, Mahnpause, Ausbuchen | ✅ |
| 2d | Betrieb auf dem Pi (HTTPS, nächtliche Sicherung, Kopie außer Haus) und Datenmigration aus der Altanwendung → **Umstieg** | ✅ |
| 3 | Zahlungen erfassen und Sammelzahlungen, nach Actual Budget buchen, Abgleich mit dem Kontoauszug (CSV) | ✅ |
| 4 | Anfragen an Institute (automatisch, gebündelt je Institut), Anlagen | ✅ |
| 5 | Öffentliche Demo, Fallstudie, Screencast | |
| 6+ | KI: Erfassung aus Fotos (mit Eval-Suite), Zahlungsabgleich, MCP-Server | |

## Bewusst später

- Handyansicht: Tabellen (Aufträge, offene Posten, Versand) als kompakte Karten statt seitlichem
  Scrollen, Navigation fürs Handy – zuerst für die Wege, die unterwegs gebraucht werden (Auftrag
  erfassen, Übersicht, Zahlung eintragen)
- Länderzeile für Anschriften im Ausland (Postleitzahlen ausländischer Angehöriger und Institute
  sind schon möglich; für Briefe gehört das Land in die letzte Zeile)
- Behördenfälle als eigener Ablauf (Prozess wird noch fachlich geklärt), inkl. Postversand an
  Behörden (Begleitschreiben ja/nein)
- Institute, die die Rechnung auf die Angehörigen ausgestellt, aber an sich selbst geschickt
  haben wollen (Anschrift und Zustellung getrennt; bis dahin von Hand: erstellen, PDF schicken,
  als versendet erfassen)
- Wiederkehrende Adressen (Bestattungsinstitute, Pflegeheime mit mehreren Bewohnern) als
  auswählbare Orte für Einsatzort und Meldeadresse
- Passkeys (WebAuthn) als Login-Alternative
- Rate-Limiting für den Login (bis dahin: nur über VPN bzw. Tailscale erreichbar)
- Selbstregistrierung und Rollen innerhalb eines Mandanten
