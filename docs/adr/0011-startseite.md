# 0011 – Startseite: „Zu tun“ statt Dauer-Alarm

**Status:** angenommen

## Kontext
Die Auftragsliste zeigte oben einen roten Balken „7 Rechnungen sind überfällig“. Gezählt wurde alles,
was rechnerisch über dem Zahlungsziel lag – auch Fälle, bei denen die Praxis bewusst wartet
(Mahnpause: Amt, Nachlassgericht, Betreuerin), bei denen gerade eine Frist läuft oder die nicht
gemahnt werden (Institute, Behörden). Rot ohne Handlungsbedarf stumpft ab: Irgendwann sieht man
nicht mehr hin, auch dann nicht, wenn wirklich etwas zu tun ist.

## Entscheidung
Eine eigene Startseite „Übersicht“ mit zwei Bereichen:

- **Zu tun** – nur, was eine Handlung braucht, je mit den betroffenen Aufträgen: Versand- und
  Anfragefehler, fällige Mahnschreiben, Druckliste, Rechnungen zur Freigabe, unvollständige
  Aufträge, fällige Wiedervorlagen, Anfragen von Hand (wenn die Automatik aus ist), Nachfassen bei
  Instituten und Behörden, ausgeschöpfte Mahnstufen, Pausen ohne Wiedervorlage, fehlgeschlagene
  Buchungen. Ist nichts offen, steht dort ruhig „Alles erledigt“.
- **Im Blick** – neutral, nur zur Information: offene Summe, laufendes Mahnverfahren, Zurückgestelltes,
  Institute im Verzug innerhalb der Schonfrist, geplanter Versand.

Die Einordnung einer offenen Rechnung ist eine reine Fachregel (`domain/uebersicht.py`):

- **Pausiert** heißt bewusst zurückgestellt – nie Alarm. Die Pause verlangt eine Wiedervorlage
  (ADR 0007, Nachtrag); ist sie fällig, erscheint der Auftrag unter „Zu tun“.
- **Angehörige**: Mahnstufe fällig oder ausgeschöpft → zu tun; dazwischen läuft das Verfahren.
- **Institute und Behörden** werden nicht gemahnt und zahlen oft später. Erst nach einer
  Schonfrist über das Zahlungsziel hinaus (Praxiseinstellung, Standard 14 Tage) heißt es
  nachfassen – bei Instituten meist: an die Angehörigen umstellen.

Der rote Balken auf der Auftragsliste entfällt; pausierte Rechnungen erscheinen in Listen grau.
Erfasste Aufträge, deren Rechnung ans Institut noch auf dessen Bestätigung wartet, sind kein
„Unvollständig“ – dafür läuft die Anfrage (ADR 0010).

**An Angehörige umstellen.** Zahlt ein Institut nach der Schonfrist nicht, ist der übliche Weg:
Rechnung stornieren, die Angehörigen werden Empfänger (zuerst mit E-Mail, sonst mit Anschrift), und
das Institut wird auf Wunsch künftig als „nimmt keine Rechnungen an“ geführt – oft schreibt man es
zum ersten Mal an und weiß vorher nicht, ob es Rechnungen annimmt. Das erledigt ein Dialog in einem
Schritt (`anwendung/umstellen.py`); danach liegt der Auftrag wieder zur Freigabe bereit, die neue
Rechnung wird wie jede andere geprüft und freigegeben.

**Wiedervorlage stellt zurück (Dezember 2026).** Auch „Aufträge vervollständigen“ zeigte Fälle, um die
sich gerade niemand kümmern kann – die Auskunft ist angefragt, der Termin gesetzt. Wer eine
Wiedervorlage setzt, hat entschieden, wann es weitergeht. Deshalb gilt für unvollständige Aufträge,
Nachfassen und ausgeschöpfte Mahnstufen: Termin in der Zukunft → nur „im Blick“, fällig → nur unter
„Wiedervorlagen“, erledigt ohne neuen Termin → wieder in der eigentlichen Aufgabe. Jeder Fall steht
an genau einer Stelle und taucht ohne Termin von selbst wieder auf.

Nicht zurückgestellt werden Freigaben (die Rechnung könnte sofort hinaus, die Wiedervorlage betrifft
oft etwas anderes), fällige Mahnschreiben (dafür gibt es die Mahnpause), Druckliste, Anfragen und
Fehler. Bei Instituten und Behörden ersetzt die Wiedervorlage damit die Mahnpause.

## Konsequenzen
- Rot bzw. Gelb bedeutet „handeln“. Wer die Startseite leer sieht, kann sich darauf verlassen.
- Die Startseite rechnet beim Aufruf alles neu (keine gespeicherten Zähler) und nutzt dieselben
  Funktionen wie Versand, offene Posten und Anfragen – sie kann ihnen nicht widersprechen.
- Neue Abläufe mit Handlungsbedarf brauchen künftig auch einen Eintrag in der Übersicht.
