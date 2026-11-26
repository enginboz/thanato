// Gemeinsame Bausteine für Rechnung und Begleitschreiben.
#let grau = luma(90)

#let brief(p, body) = {
  set text(font: "Libertinus Serif", size: 10.5pt, lang: "de")
  set page(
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
  body
}

#let wasserzeichen(text_) = place(
  center + horizon,
  rotate(-30deg, text(size: 72pt, fill: rgb(200, 0, 0, 40), weight: "bold", text_)),
)

// Briefkopf mit fester Höhe: Was danach kommt, hängt nicht von der Zahl der Kopfzeilen ab.
#let briefkopf(p, empfaenger) = block(height: 6.8cm, width: 100%)[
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
    #empfaenger.join(linebreak())
  ])
]
