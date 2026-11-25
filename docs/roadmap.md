# Roadmap

Jede Stufe ist für sich benutzbar und wird direkt produktiv ausgerollt.

| Stufe | Inhalt | Status |
|---|---|---|
| 0 | Fundament: Login, Mandanten, Praxisdaten, CI, Deployment | ✅ |
| 1 | Patient und Auftrag erfassen, Empfänger, GOÄ-Berechnung (versionierte Gebührentabelle), Rechnungs-PDF, „bezahlt“ markieren | |
| 2 | E-Mail-Versand mit Prüfliste und Freigabe (Outbox), Übersicht offen/überfällig, Datenmigration aus der Altanwendung → **Umstieg** | |
| 3 | Zahlungen erfassen, optional nach Actual Budget buchen, Sammelzahlungen | |
| 4 | Anfragen an Institute, Postversand, Mahnungen, Anlagen | |
| 5 | Öffentliche Demo, Fallstudie, Screencast | |
| 6+ | KI: Erfassung aus Fotos (mit Eval-Suite), Zahlungsabgleich, MCP-Server | |

## Bewusst später

- Passkeys (WebAuthn) als Login-Alternative
- Rate-Limiting für den Login (bis dahin: nur über VPN bzw. Tailscale erreichbar)
- Selbstregistrierung und Rollen innerhalb eines Mandanten
