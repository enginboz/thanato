# 0003 – Server-Sessions statt JWT

**Status:** angenommen

## Kontext
Frontend und API laufen unter demselben Origin. Es gibt keine Drittclients, die Tokens bräuchten.

## Entscheidung
- Login erzeugt ein zufälliges Token (256 Bit). Im Browser liegt es als `HttpOnly`-, `Secure`- und
  `SameSite=Lax`-Cookie, in der Datenbank nur sein SHA-256-Hash.
- Logout und Sperren eines Benutzers wirken sofort, weil die Sitzung serverseitig gelöscht wird.
- CSRF-Schutz: Schreibende `/api`-Anfragen brauchen den Header `X-Requested-With: thanato`.
  Cross-Origin kann ein Browser diesen Header nur nach einem CORS-Preflight senden, und den erlaubt
  die API nicht. Zusammen mit `SameSite=Lax` reicht das.
- Passwörter werden mit Argon2id gehasht. Unbekannte E-Mails durchlaufen ebenfalls eine
  Hash-Prüfung, damit die Antwortzeit nicht verrät, ob ein Konto existiert.

## Konsequenzen
- Pro Anfrage ein DB-Lookup, bei dieser Last vernachlässigbar.
- Für einen späteren MCP-Server oder andere Clients kommen eigene, eng begrenzte API-Tokens hinzu.
