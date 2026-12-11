// Anschreiben für den Postversand (Begleitschreiben oder Mahnschreiben, vor der Rechnung). Text kommt fertig aus der App.
#import "vorlage.typ": brief, briefkopf, wasserzeichen
#let d = json(bytes(sys.inputs.daten))
#let p = d.praxis

#set document(title: d.titel, author: p.praxisname)
#show: brief.with(p)

#if d.entwurf { wasserzeichen[ENTWURF] }

#briefkopf(p, d.empfaenger)

#align(right, d.datum)
#v(1cm)

#if d.at("betreff", default: none) != none [
  #strong(d.betreff)
  #v(0.5cm)
]

#set par(justify: true)
#for absatz in d.absaetze [
  #absatz.join(linebreak())
  #parbreak()
]

// GiroCode nur, wenn die beigelegte Rechnung keinen aktuellen hat (übernommene Rechnungen).
#if "girocode" in sys.inputs {
  v(0.5cm)
  block(width: 2.8cm)[
    #image(bytes(sys.inputs.girocode), format: "svg", width: 2.6cm)
    #v(2pt, weak: true)
    #text(size: 7pt)[Mit der Banking-App \ scannen (GiroCode)]
  ]
}
