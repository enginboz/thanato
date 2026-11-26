// Begleitschreiben für den Postversand (Seite vor der Rechnung). Text kommt fertig aus der App.
#import "vorlage.typ": brief, briefkopf, wasserzeichen
#let d = json(bytes(sys.inputs.daten))
#let p = d.praxis

#set document(title: "Begleitschreiben zur Rechnung " + d.nummer, author: p.praxisname)
#show: brief.with(p)

#if d.entwurf { wasserzeichen[ENTWURF] }

#briefkopf(p, d.empfaenger)

#align(right, d.datum)
#v(1cm)

#set par(justify: true)
#for absatz in d.absaetze [
  #absatz.join(linebreak())
  #parbreak()
]
