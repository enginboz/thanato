// Rechnungsvorlage. Alle Werte kommen fertig formatiert aus thanato/pdf/__init__.py.
#let d = json(bytes(sys.inputs.daten))
#let p = d.praxis
#let grau = luma(90)

#set document(title: "Rechnung " + d.nummer, author: p.praxisname)
#set text(font: "Libertinus Serif", size: 10.5pt, lang: "de")
#set page(
  paper: "a4",
  margin: (top: 2cm, bottom: 2.6cm, left: 2.5cm, right: 2cm),
  footer: [
    #set text(size: 8pt, fill: grau)
    #line(length: 100%, stroke: 0.4pt + luma(180))
    #grid(
      columns: (1fr, 1fr, 1fr),
      [#p.praxisname \ #p.adresse],
      [IBAN: #p.iban \ #if p.bic != "" [BIC: #p.bic]],
      align(right)[#if p.steuernummer != "" [Steuernummer: #p.steuernummer]],
    )
  ],
)

#if d.storniert {
  place(center + horizon, rotate(-30deg, text(size: 72pt, fill: rgb(200, 0, 0, 40), weight: "bold")[STORNIERT]))
}

// Briefkopf mit fester Höhe: Was danach kommt, hängt nicht von der Zahl der Kopfzeilen ab.
#block(height: 6.8cm, width: 100%)[
  #align(right)[
    #text(size: 15pt, weight: "bold", p.praxisname) \
    #if p.berufsbezeichnung != "" [#p.berufsbezeichnung \ ]
    #if p.zusatz != "" [#p.zusatz \ ]
    #set text(size: 9pt, fill: grau)
    #p.adresse \
    #if p.telefon != "" [Tel. #p.telefon]
    #if p.telefon != "" and p.email != "" [ · ]
    #if p.email != "" [#p.email]
  ]
  // Anschriftfeld für Fensterumschläge – absolut an derselben Stelle wie die bisherigen
  // Rechnungen (Seitenoberkante bis Absenderzeile 4,6 cm, bis Empfänger 5,35 cm, links 2,5 cm).
  // Die Lage wird in tests/test_pdf.py am fertigen PDF nachgemessen.
  #place(top + left, dy: 2.68cm, text(size: 8pt, fill: grau)[#p.praxisname · #p.adresse])
  #place(top + left, dy: 3.45cm, block(width: 9cm)[
    #set text(size: 11pt)
    #d.empfaenger.join(linebreak())
  ])
]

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
