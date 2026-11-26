// Rechnungsvorlage. Alle Werte kommen fertig formatiert aus thanato/pdf/__init__.py.
#import "vorlage.typ": brief, briefkopf, grau, wasserzeichen
#let d = json(bytes(sys.inputs.daten))
#let p = d.praxis

#set document(title: "Rechnung " + d.nummer, author: p.praxisname)
#show: brief.with(p)

#if d.storniert { wasserzeichen[STORNIERT] }
#if d.entwurf { wasserzeichen[ENTWURF] }

#briefkopf(p, d.empfaenger)

#grid(
  columns: (1fr, auto),
  text(size: 17pt, weight: "bold")[Rechnung],
  align(right, table(
    columns: 2,
    stroke: none,
    inset: (x: 0pt, y: 2pt),
    column-gutter: 10pt,
    align: (left, right),
    [Rechnungsnummer:], [*#d.nummer*],
    [Rechnungsdatum:], d.rechnungsdatum,
    [Leichenschau am:], d.leistungsdatum,
  )),
)

#v(4pt)
#d.verstorbene_bezeichnung: #d.verstorbene

#v(10pt)
#table(
  columns: (auto, 1fr, auto),
  stroke: (x, y) => if y == 0 { (bottom: 0.6pt) } else { (bottom: 0.3pt + luma(210)) },
  inset: (x: 4pt, y: 6pt),
  align: (left, left, right),
  table.header([*Leistung*], [*Beschreibung*], [*Betrag (€)*]),
  ..d.positionen.map(pos => (pos.kurz, pos.beschreibung, pos.betrag)).flatten(),
  table.cell(colspan: 2, align: right, stroke: none)[*Summe*],
  table.cell(stroke: (top: 0.8pt))[*#d.summe*],
)

#v(14pt)
#grid(
  columns: (1fr, auto),
  column-gutter: 1cm,
  [
    Bitte überweisen Sie den Betrag unter Angabe der Rechnungsnummer auf folgendes Konto:

    #pad(left: 1em, table(
      columns: 2,
      stroke: none,
      inset: (x: 0pt, y: 2pt),
      column-gutter: 10pt,
      [Kontoinhaber:], [#p.kontoinhaber],
      [IBAN:], [#p.iban],
      ..if p.bic != "" { ([BIC:], [#p.bic]) },
      [Verwendungszweck:], [Rechnung #d.nummer],
    ))
  ],
  // GiroCode (EPC-QR): Banking-Apps übernehmen Empfänger, IBAN, Betrag und Verwendungszweck.
  if "girocode" in sys.inputs {
    align(center, block(width: 2.8cm)[
      #image(bytes(sys.inputs.girocode), format: "svg", width: 2.6cm)
      #v(2pt, weak: true)
      #text(size: 7pt, fill: grau)[Mit der Banking-App \ scannen (GiroCode)]
    ])
  },
)

#v(4pt)
#text(size: 9pt, fill: grau)[
  Gemäß § 12, 1 GOÄ ist die Rechnung sofort fällig. Spätestens 30 Tage nach Zugang tritt gemäß
  § 286 III BGB Verzug ein.
]
