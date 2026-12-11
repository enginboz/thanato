import uuid
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from thanato.db import Base
from thanato.domain.anschrift import Geschlecht
from thanato.domain.empfaenger import EmpfaengerArt, InstitutRechnungen
from thanato.domain.status import AuftragStatus

# Füllt mandant_id beim INSERT aus dem Transaktionskontext (ADR 0002). Fehlt der Kontext, ist der
# Wert NULL und das INSERT scheitert an NOT NULL – es kann also nie ein Datensatz ohne Mandant
# entstehen.
_MANDANT_AUS_KONTEXT = text("nullif(current_setting('app.mandant_id', true), '')::uuid")


def _enum(e: type[StrEnum]) -> Enum:
    return Enum(
        e,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda x: [m.value for m in x],
    )


class Zeitstempel:
    erstellt_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    geaendert_am: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )


class Mandant(Zeitstempel, Base):
    """Eine Praxis bzw. ein Arzt. Alle fachlichen Daten gehören genau einem Mandanten."""

    __tablename__ = "mandant"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))


class Benutzer(Zeitstempel, Base):
    __tablename__ = "benutzer"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    mandant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mandant.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    passwort_hash: Mapped[str] = mapped_column(String(200))
    aktiv: Mapped[bool] = mapped_column(default=True)

    mandant: Mapped[Mandant] = relationship(lazy="joined")


class Sitzung(Base):
    """Server-seitige Login-Sitzung. Gespeichert wird nur der SHA-256-Hash des Tokens."""

    __tablename__ = "sitzung"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    benutzer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("benutzer.id", ondelete="CASCADE"), index=True
    )
    erstellt_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    laeuft_ab_am: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    benutzer: Mapped[Benutzer] = relationship(lazy="joined")


class Stammdaten(Zeitstempel, Base):
    """Praxisdaten für Rechnungen. Mandantenbezogen, per Row-Level-Security geschützt."""

    __tablename__ = "stammdaten"

    mandant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mandant.id", ondelete="CASCADE"), primary_key=True
    )
    praxisname: Mapped[str] = mapped_column(String(200))
    berufsbezeichnung: Mapped[str | None] = mapped_column(String(200))
    zusatz: Mapped[str | None] = mapped_column(String(200))
    strasse: Mapped[str] = mapped_column(String(120))
    hausnummer: Mapped[str] = mapped_column(String(20))
    plz: Mapped[str] = mapped_column(String(10))
    ort: Mapped[str] = mapped_column(String(120))
    telefon: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(254))
    iban: Mapped[str] = mapped_column(String(34))
    kontoinhaber: Mapped[str | None] = mapped_column(String(70))
    """Nur wenn abweichend vom Praxisnamen – muss dem Namen bei der Bank entsprechen."""
    bic: Mapped[str | None] = mapped_column(String(11))
    steuernummer: Mapped[str | None] = mapped_column(String(30))
    bundesland: Mapped[str] = mapped_column(String(2), server_default="BY")
    versand_wartezeit_werktage: Mapped[int] = mapped_column(server_default="2")
    """Freigegebene Rechnungen gehen frühestens so viele Werktage nach der Leichenschau hinaus."""
    erinnerung_nach_tagen: Mapped[int] = mapped_column(server_default="10")
    """Zahlungserinnerung frühestens so viele Tage nach Ablauf des Zahlungsziels."""
    mahnfrist_tage: Mapped[int] = mapped_column(server_default="14")
    """Neue Zahlungsfrist in Zahlungserinnerung und Mahnung (ab Zugang)."""
    anfrage_wartezeit_werktage: Mapped[int] = mapped_column(server_default="2")
    """Anfrage zur Beauftragung frühestens so viele Werktage nach der Leichenschau."""
    anfrage_frist_tage: Mapped[int] = mapped_column(server_default="7")
    """So lange wird auf die Antwort des Instituts gewartet (Wiedervorlage)."""
    anfragen_automatisch: Mapped[bool] = mapped_column(server_default="true")
    """Anfragen zur Beauftragung von selbst senden (gebündelt je Institut, Werktag 9 Uhr)."""
    nachfassen_nach_tagen: Mapped[int] = mapped_column(server_default="14")
    """Institute und Behörden (nicht gemahnt): so viele Tage Verzug, bis die Übersicht zum
    Nachfassen auffordert (domain/uebersicht.py)."""


class MandantBezogen:
    """Basis aller mandantenbezogenen Tabellen.

    `UNIQUE (mandant_id, id)` erlaubt zusammengesetzte Fremdschlüssel: Verweise zwischen Tabellen
    müssen innerhalb desselben Mandanten bleiben. Normale Fremdschlüssel würden an
    Row-Level-Security vorbei auch auf Zeilen fremder Mandanten zeigen dürfen.
    """

    __mapper_args__ = {"eager_defaults": True}  # noqa: RUF012

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    @declared_attr
    def mandant_id(cls) -> Mapped[uuid.UUID]:  # noqa: N805
        return mapped_column(
            ForeignKey("mandant.id", ondelete="CASCADE"),
            server_default=_MANDANT_AUS_KONTEXT,
            index=True,
        )


def _mandant_fk(spalte: str, ziel: str, ondelete: str | None = None) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["mandant_id", spalte], [f"{ziel}.mandant_id", f"{ziel}.id"], ondelete=ondelete
    )


class OrganisationTyp(StrEnum):
    BESTATTUNGSINSTITUT = "bestattungsinstitut"
    BEHOERDE = "behoerde"
    BETREUUNG = "betreuung"  # rechtliche Betreuer/innen bzw. Betreuungsbüros


class Anrede(StrEnum):
    FRAU = "frau"
    HERR = "herr"


class Organisation(MandantBezogen, Zeitstempel, Base):
    """Bestattungsinstitut, Behörde oder Betreuung. Wird über viele Aufträge hinweg
    wiederverwendet. Bei Betreuungen ist `name` aus Vor- und Nachname gebildet."""

    __tablename__ = "organisation"
    __table_args__ = (UniqueConstraint("mandant_id", "id"),)

    typ: Mapped[OrganisationTyp] = mapped_column(_enum(OrganisationTyp))
    name: Mapped[str] = mapped_column(String(200))
    strasse: Mapped[str | None] = mapped_column(String(120))
    hausnummer: Mapped[str | None] = mapped_column(String(20))
    plz: Mapped[str | None] = mapped_column(String(10))
    ort: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    telefon: Mapped[str | None] = mapped_column(String(50))
    rechnungsmodus: Mapped[InstitutRechnungen] = mapped_column(
        _enum(InstitutRechnungen),
        default=InstitutRechnungen.DIREKT,
        server_default=InstitutRechnungen.DIREKT.value,
    )
    """Nur für Bestattungsinstitute: ob und wie sie Rechnungen annehmen."""
    vermerk: Mapped[str | None] = mapped_column(String(100))
    """Vermerk über der Anschrift (Modus „weiterleitung“); leer = Standardvermerk."""
    beauftragung_erfragen: Mapped[bool] = mapped_column(default=False, server_default="false")
    """Nur Institute: Vor der Rechnung immer bestätigen lassen, dass sie beauftragt wurden."""
    auskunft_bestattungsinstitut: Mapped[bool] = mapped_column(
        default=False, server_default="false"
    )
    """Nur Behörden: gibt Auskunft, welches Institut beauftragt wurde (domain/ermittlung.py)."""
    anrede: Mapped[Anrede | None] = mapped_column(_enum(Anrede))
    """Nur bei Betreuungen: persönliche Anrede in Mail und Brief (sonst „Damen und Herren“)."""
    vorname: Mapped[str | None] = mapped_column(String(120))
    nachname: Mapped[str | None] = mapped_column(String(120))
    bemerkung: Mapped[str | None] = mapped_column(Text)
    aktiv: Mapped[bool] = mapped_column(default=True)


class Beauftragung(StrEnum):
    """Ob das Bestattungsinstitut wirklich beauftragt wurde (Anfrage vor der Rechnung)."""

    NICHT_ERFRAGEN = "nicht_erfragen"
    OFFEN = "offen"  # noch zu erfragen
    ANGEFRAGT = "angefragt"
    BESTAETIGT = "bestaetigt"


class MeldeadresseArt(StrEnum):
    WIE_EINSATZORT = "wie_einsatzort"
    ABWEICHEND = "abweichend"
    UNBEKANNT = "unbekannt"


class FahrstreckeQuelle(StrEnum):
    BERECHNET = "berechnet"
    MANUELL = "manuell"


class Auftrag(MandantBezogen, Zeitstempel, Base):
    __tablename__ = "auftrag"
    __table_args__ = (
        UniqueConstraint("mandant_id", "id"),
        UniqueConstraint("mandant_id", "nummer"),
        _mandant_fk("bestattungsinstitut_id", "organisation"),
        _mandant_fk("empfaenger_behoerde_id", "organisation"),
        CheckConstraint(
            "fahrstrecke_km IS NULL OR fahrstrecke_km >= 0", name="fahrstrecke_positiv"
        ),
        CheckConstraint(
            "(empfaenger_art IN ('behoerde', 'nachlass')) = (empfaenger_behoerde_id IS NOT NULL)",
            name="empfaenger_behoerde_passend",
        ),
        # Meldeadresse ist genau dann gespeichert, wenn sie vom Einsatzort abweicht
        CheckConstraint(
            "CASE WHEN meldeadresse_art = 'abweichend' "
            "THEN melde_strasse IS NOT NULL AND melde_hausnummer IS NOT NULL "
            "AND melde_plz IS NOT NULL AND melde_ort IS NOT NULL "
            "ELSE melde_strasse IS NULL AND melde_hausnummer IS NULL "
            "AND melde_plz IS NULL AND melde_ort IS NULL END",
            name="meldeadresse_vollstaendig",
        ),
    )

    nummer: Mapped[int]
    datum: Mapped[date] = mapped_column(Date)
    uhrzeit: Mapped[time] = mapped_column(Time)
    status: Mapped[AuftragStatus] = mapped_column(
        _enum(AuftragStatus), default=AuftragStatus.ERFASST, index=True
    )
    besondere_umstaende: Mapped[bool] = mapped_column(default=False)
    bemerkung: Mapped[str | None] = mapped_column(Text)
    wiedervorlage_am: Mapped[date | None] = mapped_column(Date)
    """Wann sich die Praxis wieder um den Auftrag kümmern will (domain/wiedervorlage.py)."""
    wiedervorlage_notiz: Mapped[str | None] = mapped_column(String(500))

    verstorbene_nachname: Mapped[str] = mapped_column(String(120))
    verstorbene_vorname: Mapped[str] = mapped_column(String(120))
    verstorbene_geburtsdatum: Mapped[date] = mapped_column(Date)
    verstorbene_geschlecht: Mapped[Geschlecht] = mapped_column(_enum(Geschlecht))

    einsatzort_strasse: Mapped[str] = mapped_column(String(120))
    einsatzort_hausnummer: Mapped[str] = mapped_column(String(20))
    einsatzort_plz: Mapped[str] = mapped_column(String(10))
    einsatzort_ort: Mapped[str] = mapped_column(String(120))

    meldeadresse_art: Mapped[MeldeadresseArt] = mapped_column(
        _enum(MeldeadresseArt),
        default=MeldeadresseArt.WIE_EINSATZORT,
        server_default=MeldeadresseArt.WIE_EINSATZORT.value,
    )
    melde_strasse: Mapped[str | None] = mapped_column(String(120))
    melde_hausnummer: Mapped[str | None] = mapped_column(String(20))
    melde_plz: Mapped[str | None] = mapped_column(String(10))
    melde_ort: Mapped[str | None] = mapped_column(String(120))

    fahrstrecke_km: Mapped[int | None]
    fahrstrecke_quelle: Mapped[FahrstreckeQuelle | None] = mapped_column(_enum(FahrstreckeQuelle))

    bestattungsinstitut_id: Mapped[uuid.UUID | None] = mapped_column()
    beauftragung: Mapped[Beauftragung] = mapped_column(
        _enum(Beauftragung),
        default=Beauftragung.NICHT_ERFRAGEN,
        server_default=Beauftragung.NICHT_ERFRAGEN.value,
    )
    """Solange offen oder angefragt, geht keine Rechnung an das Institut (domain/anfrage.py)."""
    empfaenger_art: Mapped[EmpfaengerArt] = mapped_column(
        _enum(EmpfaengerArt),
        default=EmpfaengerArt.AUTOMATISCH,
        server_default=EmpfaengerArt.AUTOMATISCH.value,
    )
    """Gewählter Rechnungsempfänger. Bei „angehoeriger“ ist die Angehörige markiert, bei
    „bestattungsinstitut“ ist es immer das zugeordnete Institut (siehe domain/empfaenger.py)."""
    empfaenger_behoerde_id: Mapped[uuid.UUID | None] = mapped_column()

    bestattungsinstitut: Mapped[Organisation | None] = relationship(
        foreign_keys=[bestattungsinstitut_id],
        primaryjoin="Auftrag.bestattungsinstitut_id == Organisation.id",
        lazy="joined",
    )
    empfaenger_behoerde: Mapped[Organisation | None] = relationship(
        foreign_keys=[empfaenger_behoerde_id],
        primaryjoin="Auftrag.empfaenger_behoerde_id == Organisation.id",
        lazy="joined",
    )
    angehoerige: Mapped[list["Angehoeriger"]] = relationship(
        back_populates="auftrag",
        primaryjoin="Auftrag.id == Angehoeriger.auftrag_id",
        foreign_keys="Angehoeriger.auftrag_id",
        cascade="all, delete-orphan",
        order_by="Angehoeriger.reihenfolge",
        lazy="selectin",
    )
    rechnungen: Mapped[list["Rechnung"]] = relationship(
        back_populates="auftrag",
        primaryjoin="Auftrag.id == Rechnung.auftrag_id",
        foreign_keys="Rechnung.auftrag_id",
        order_by="Rechnung.version",
        lazy="selectin",
    )
    versandauftraege: Mapped[list["Versandauftrag"]] = relationship(
        back_populates="auftrag",
        primaryjoin="Auftrag.id == Versandauftrag.auftrag_id",
        foreign_keys="Versandauftrag.auftrag_id",
        order_by="Versandauftrag.erstellt_am",
        lazy="selectin",
    )
    beteiligungen: Mapped[list["Beteiligung"]] = relationship(
        primaryjoin="Auftrag.id == Beteiligung.auftrag_id",
        foreign_keys="Beteiligung.auftrag_id",
        cascade="all, delete-orphan",
        order_by="Beteiligung.reihenfolge",
        lazy="selectin",
    )
    """Beteiligte Behörden und Betreuungen – etwa die Polizei, die im Sonderfall die Rechnung
    bekommt. Der Empfänger „Behörde“ wird aus ihnen gewählt."""
    anlagen: Mapped[list["Anlage"]] = relationship(
        primaryjoin="Auftrag.id == Anlage.auftrag_id",
        foreign_keys="Anlage.auftrag_id",
        cascade="all, delete-orphan",
        order_by="Anlage.erstellt_am.desc()",
        lazy="selectin",
    )
    ereignisse: Mapped[list["Ereignis"]] = relationship(
        back_populates="auftrag",
        primaryjoin="Auftrag.id == Ereignis.auftrag_id",
        foreign_keys="Ereignis.auftrag_id",
        cascade="all, delete-orphan",
        order_by="Ereignis.zeitpunkt.desc()",
        lazy="selectin",
    )


class Angehoeriger(MandantBezogen, Zeitstempel, Base):
    __tablename__ = "angehoeriger"
    __table_args__ = (
        _mandant_fk("auftrag_id", "auftrag", ondelete="CASCADE"),
        # Höchstens ein Rechnungsempfänger pro Auftrag
        Index(
            "ux_angehoeriger_ein_empfaenger",
            "auftrag_id",
            unique=True,
            postgresql_where=text("ist_rechnungsempfaenger"),
        ),
    )

    auftrag_id: Mapped[uuid.UUID] = mapped_column(index=True)
    reihenfolge: Mapped[int] = mapped_column(server_default="0")
    """Position in der Liste – „die erste Angehörige“ der Empfängerregel."""
    vorname: Mapped[str | None] = mapped_column(String(120))
    nachname: Mapped[str] = mapped_column(String(120))
    verwandtschaft: Mapped[str | None] = mapped_column(String(80))
    telefon: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(254))
    strasse: Mapped[str | None] = mapped_column(String(120))
    hausnummer: Mapped[str | None] = mapped_column(String(20))
    plz: Mapped[str | None] = mapped_column(String(10))
    ort: Mapped[str | None] = mapped_column(String(120))
    ist_rechnungsempfaenger: Mapped[bool] = mapped_column(default=False)
    anrede: Mapped[Anrede | None] = mapped_column(_enum(Anrede))

    auftrag: Mapped[Auftrag] = relationship(
        back_populates="angehoerige",
        foreign_keys=[auftrag_id],
        primaryjoin="Angehoeriger.auftrag_id == Auftrag.id",
    )


class Beteiligung(MandantBezogen, Base):
    __tablename__ = "beteiligung"
    __table_args__ = (
        UniqueConstraint("auftrag_id", "organisation_id"),
        _mandant_fk("auftrag_id", "auftrag", ondelete="CASCADE"),
        _mandant_fk("organisation_id", "organisation"),
    )

    auftrag_id: Mapped[uuid.UUID] = mapped_column(index=True)
    organisation_id: Mapped[uuid.UUID] = mapped_column(index=True)
    reihenfolge: Mapped[int] = mapped_column(server_default="0")

    organisation: Mapped[Organisation] = relationship(
        foreign_keys=[organisation_id],
        primaryjoin="Beteiligung.organisation_id == Organisation.id",
        lazy="joined",
    )


class Anlage(MandantBezogen, Zeitstempel, Base):
    """Datei zum Auftrag (Schreiben, Foto, E-Mail als .eml). Liegt in der Datenbank – damit gilt die
    Mandantentrennung, und sie ist in der nächtlichen Sicherung."""

    __tablename__ = "anlage"
    __table_args__ = (
        _mandant_fk("auftrag_id", "auftrag", ondelete="CASCADE"),
        CheckConstraint("groesse >= 0", name="anlage_groesse"),
    )

    auftrag_id: Mapped[uuid.UUID] = mapped_column(index=True)
    dateiname: Mapped[str] = mapped_column(String(255))
    beschreibung: Mapped[str | None] = mapped_column(String(255))
    art: Mapped[str] = mapped_column(String(20))
    """Erkannt am Inhalt: pdf, png, jpeg, gif, webp – sonst „datei“ (nur zum Herunterladen)."""
    groesse: Mapped[int]
    inhalt: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    benutzer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("benutzer.id", ondelete="SET NULL")
    )
    benutzer: Mapped[Benutzer | None] = relationship(lazy="joined")


class RechnungStatus(StrEnum):
    OFFEN = "offen"
    BEZAHLT = "bezahlt"
    STORNIERT = "storniert"
    AUSGEBUCHT = "ausgebucht"  # uneinbringlich – eine spätere Zahlung lässt sich noch erfassen


class ZahlungQuelle(StrEnum):
    VON_HAND = "von_hand"
    KONTOAUSZUG = "kontoauszug"


class BuchungStatus(StrEnum):
    KEINE = "keine"  # Buchhaltung nicht eingerichtet (oder vor ihrer Einrichtung erfasst)
    AUSSTEHEND = "ausstehend"
    GEBUCHT = "gebucht"
    FEHLGESCHLAGEN = "fehlgeschlagen"


class Zahlung(MandantBezogen, Zeitstempel, Base):
    """Ein Zahlungseingang. Er kann mehrere Rechnungen begleichen (Sammelzahlung, etwa wenn ein
    Institut mehrere Fälle auf einmal überweist)."""

    __tablename__ = "zahlung"
    __table_args__ = (
        UniqueConstraint("mandant_id", "id"),
        UniqueConstraint("mandant_id", "bank_schluessel"),
        CheckConstraint("betrag > 0", name="zahlung_betrag_positiv"),
    )

    eingang_am: Mapped[date] = mapped_column(Date)
    betrag: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    zahler: Mapped[str | None] = mapped_column(String(200))
    """Optional – beim Kontoauszug der Name laut Bank."""
    verwendungszweck: Mapped[str | None] = mapped_column(Text)
    quelle: Mapped[ZahlungQuelle] = mapped_column(_enum(ZahlungQuelle))
    bank_schluessel: Mapped[str | None] = mapped_column(String(64))
    """Fingerabdruck der Bankzeile (Kontoauszug) – dieselbe Zeile wird nie zweimal übernommen."""
    benutzer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("benutzer.id", ondelete="SET NULL")
    )
    buchung: Mapped[BuchungStatus] = mapped_column(
        _enum(BuchungStatus),
        default=BuchungStatus.KEINE,
        server_default=BuchungStatus.KEINE.value,
    )
    """Buchung in der Buchhaltung (Actual) – erledigt der Worker, höchstens einmal."""
    buchung_fehler: Mapped[str | None] = mapped_column(Text)
    gebucht_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    posten: Mapped[list["Zahlungsposten"]] = relationship(
        back_populates="zahlung",
        primaryjoin="Zahlung.id == Zahlungsposten.zahlung_id",
        foreign_keys="Zahlungsposten.zahlung_id",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def rechnungsnummern(self) -> list[str]:
        return sorted(p.rechnung.nummer for p in self.posten)


class Zahlungsposten(MandantBezogen, Base):
    """Welcher Teil einer Zahlung auf welche Rechnung entfällt."""

    __tablename__ = "zahlungsposten"
    __table_args__ = (
        UniqueConstraint("zahlung_id", "rechnung_id"),
        _mandant_fk("zahlung_id", "zahlung", ondelete="CASCADE"),
        _mandant_fk("rechnung_id", "rechnung"),
    )

    zahlung_id: Mapped[uuid.UUID] = mapped_column(index=True)
    rechnung_id: Mapped[uuid.UUID] = mapped_column(index=True)
    betrag: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    zahlung: Mapped[Zahlung] = relationship(
        back_populates="posten",
        foreign_keys=[zahlung_id],
        primaryjoin="Zahlungsposten.zahlung_id == Zahlung.id",
        lazy="joined",
    )
    rechnung: Mapped["Rechnung"] = relationship(
        back_populates="zahlungsposten",
        foreign_keys=[rechnung_id],
        primaryjoin="Zahlungsposten.rechnung_id == Rechnung.id",
    )


class Versandweg(StrEnum):
    EMAIL = "email"
    POST = "post"


GEBUEHRENORDNUNG_UEBERNOMMEN = "Altanwendung"
"""Kennung übernommener Rechnungen: ohne Positionen, maßgeblich ist das Original-PDF."""


class Rechnung(MandantBezogen, Zeitstempel, Base):
    """Unveränderliche Rechnung. Empfänger, Praxisdaten und Leistungsdaten sind beim Erstellen als
    Schnappschuss gespeichert – spätere Änderungen am Auftrag oder an den Stammdaten wirken sich
    nicht auf bestehende Rechnungen aus."""

    __tablename__ = "rechnung"
    __table_args__ = (
        UniqueConstraint("mandant_id", "id"),
        UniqueConstraint("mandant_id", "nummer"),
        UniqueConstraint("auftrag_id", "version"),
        _mandant_fk("auftrag_id", "auftrag"),
        # Höchstens eine nicht stornierte Rechnung pro Auftrag
        Index(
            "ux_rechnung_eine_gueltige",
            "auftrag_id",
            unique=True,
            postgresql_where=text("status <> 'storniert'"),
        ),
    )

    auftrag_id: Mapped[uuid.UUID] = mapped_column(index=True)
    version: Mapped[int]
    nummer: Mapped[str] = mapped_column(String(30))
    rechnungsdatum: Mapped[date] = mapped_column(Date)
    gebuehrenordnung: Mapped[str] = mapped_column(String(30))
    summe: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[RechnungStatus] = mapped_column(
        _enum(RechnungStatus), default=RechnungStatus.OFFEN
    )
    empfaenger_zeilen: Mapped[list[str]] = mapped_column(JSONB)
    empfaenger_email: Mapped[str | None] = mapped_column(String(254))
    praxis: Mapped[dict[str, Any]] = mapped_column(JSONB)
    leistung: Mapped[dict[str, Any]] = mapped_column(JSONB)
    bezahlt_am: Mapped[date | None] = mapped_column(Date)
    storniert_am: Mapped[date | None] = mapped_column(Date)
    storno_grund: Mapped[str | None] = mapped_column(Text)
    ausgebucht_am: Mapped[date | None] = mapped_column(Date)
    ausbuchungsgrund: Mapped[str | None] = mapped_column(Text)
    mahnpause: Mapped[bool] = mapped_column(default=False, server_default="false")
    """Nicht mahnen – z. B. bei vereinbarter Ratenzahlung."""
    versendet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    versandweg: Mapped[Versandweg | None] = mapped_column(_enum(Versandweg))
    pdf_archiv: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    """Das tatsächlich versendete PDF – unveränderlich aufbewahrt (Aufbewahrungspflicht)."""

    auftrag: Mapped[Auftrag] = relationship(
        back_populates="rechnungen",
        foreign_keys=[auftrag_id],
        primaryjoin="Rechnung.auftrag_id == Auftrag.id",
    )
    versandauftraege: Mapped[list["Versandauftrag"]] = relationship(
        back_populates="rechnung",
        primaryjoin="Rechnung.id == Versandauftrag.rechnung_id",
        foreign_keys="Versandauftrag.rechnung_id",
        order_by="Versandauftrag.erstellt_am",
        lazy="selectin",
    )
    zahlungsposten: Mapped[list[Zahlungsposten]] = relationship(
        back_populates="rechnung",
        primaryjoin="Rechnung.id == Zahlungsposten.rechnung_id",
        foreign_keys="Zahlungsposten.rechnung_id",
        lazy="selectin",
    )

    @property
    def zahlungen(self) -> list[Zahlung]:
        return sorted((p.zahlung for p in self.zahlungsposten), key=lambda z: z.eingang_am)

    positionen: Mapped[list["Rechnungsposition"]] = relationship(
        primaryjoin="Rechnung.id == Rechnungsposition.rechnung_id",
        foreign_keys="Rechnungsposition.rechnung_id",
        cascade="all, delete-orphan",
        order_by="Rechnungsposition.reihenfolge",
        lazy="selectin",
    )

    @property
    def uebernommen(self) -> bool:
        """Aus der Altanwendung übernommen: Das PDF lässt sich nicht neu erzeugen, `pdf_archiv`
        enthält das damals versendete Original."""
        return self.gebuehrenordnung == GEBUEHRENORDNUNG_UEBERNOMMEN


class Rechnungsposition(MandantBezogen, Base):
    __tablename__ = "rechnungsposition"
    __table_args__ = (_mandant_fk("rechnung_id", "rechnung", ondelete="CASCADE"),)

    rechnung_id: Mapped[uuid.UUID] = mapped_column(index=True)
    reihenfolge: Mapped[int]
    kurz: Mapped[str] = mapped_column(String(60))
    beschreibung: Mapped[str] = mapped_column(Text)
    betrag: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Ereignis(MandantBezogen, Base):
    """Verlauf eines Auftrags: wer hat wann was getan."""

    __tablename__ = "ereignis"
    __table_args__ = (_mandant_fk("auftrag_id", "auftrag", ondelete="CASCADE"),)

    auftrag_id: Mapped[uuid.UUID] = mapped_column(index=True)
    # clock_timestamp statt now(): now() ist die Startzeit der Transaktion, mehrere Ereignisse
    # einer Anfrage hätten sonst denselben Zeitpunkt und keine verlässliche Reihenfolge.
    zeitpunkt: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    benutzer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("benutzer.id", ondelete="SET NULL")
    )
    text: Mapped[str] = mapped_column(Text)
    notiz: Mapped[bool] = mapped_column(default=False, server_default="false")
    """Von Hand eingetragen (z. B. ein Telefonat) – nur solche lassen sich wieder löschen, und nur
    von dem, der sie geschrieben hat. Alles andere ist Protokoll und unveränderlich."""

    auftrag: Mapped[Auftrag] = relationship(
        back_populates="ereignisse",
        foreign_keys=[auftrag_id],
        primaryjoin="Ereignis.auftrag_id == Auftrag.id",
    )
    benutzer: Mapped[Benutzer | None] = relationship(lazy="joined")


class VersandStatus(StrEnum):
    GEPLANT = "geplant"
    IN_ARBEIT = "in_arbeit"
    GESENDET = "gesendet"
    FEHLGESCHLAGEN = "fehlgeschlagen"
    UNKLAR = "unklar"  # Versand begonnen, Ausgang ungewiss – nie automatisch wiederholen
    ABGEBROCHEN = "abgebrochen"


class Versandauftrag(MandantBezogen, Zeitstempel, Base):
    """Outbox (ADR 0006). E-Mail: Die Freigabe erzeugt die Rechnung in derselben Transaktion, der
    Worker verschickt sie zum Termin. Brief: Die Freigabe legt nur die Nummer fest; die Rechnung
    entsteht erst beim Drucken – mit dem Drucktag als Rechnungsdatum."""

    __tablename__ = "versandauftrag"
    __table_args__ = (
        UniqueConstraint("mandant_id", "id"),
        _mandant_fk("auftrag_id", "auftrag"),
        _mandant_fk("rechnung_id", "rechnung"),
        CheckConstraint(
            "mahnstufe IS NULL OR mahnstufe IN (1, 2)", name="versandauftrag_mahnstufe"
        ),
        # Höchstens ein laufender Versand je Auftrag
        Index(
            "ux_versandauftrag_ein_offener",
            "auftrag_id",
            unique=True,
            postgresql_where=text("status IN ('geplant', 'in_arbeit', 'fehlgeschlagen', 'unklar')"),
        ),
    )

    auftrag_id: Mapped[uuid.UUID] = mapped_column(index=True)
    rechnung_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    """Bei Briefen leer bis zum ersten Druck."""
    rechnungsnummer: Mapped[str] = mapped_column(String(30))
    """Bei der Freigabe festgelegt; die Rechnung bekommt genau diese Nummer."""
    mahnstufe: Mapped[int | None]
    """Leer: Versand der Rechnung. 1: Zahlungserinnerung, 2: Mahnung (domain.mahnwesen)."""
    frist: Mapped[date | None] = mapped_column(Date)
    """Mahnschreiben: neue Zahlungsfrist (bei Briefen beim Druck festgelegt)."""
    empfaenger_zeilen: Mapped[list[str] | None] = mapped_column(JSONB)
    """Mahnschreiben: Anschrift (aktueller Stand des Empfängers, die Rechnung hat ihren eigenen)."""
    weg: Mapped[Versandweg] = mapped_column(_enum(Versandweg))
    empfaenger_email: Mapped[str | None] = mapped_column(String(254))
    geplant_fuer: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[VersandStatus] = mapped_column(
        _enum(VersandStatus), default=VersandStatus.GEPLANT, index=True
    )
    rechnung_bei_freigabe_erstellt: Mapped[bool]
    """True: Die Rechnung entsteht durch diesen Versand (Freigabe bzw. Druck) und wird beim
    Abbrechen verworfen. False: Sie war vorher schon da und bleibt bestehen."""
    betreff: Mapped[str] = mapped_column(String(255))
    text: Mapped[str] = mapped_column(Text)
    """Mailtext (bei der Freigabe festgelegt) bzw. Begleitschreiben (beim Druck festgelegt)."""
    versuche: Mapped[int] = mapped_column(default=0)
    letzter_fehler: Mapped[str | None] = mapped_column(Text)
    gesendet_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gedruckt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Brief: erster Druck. Erst danach lässt er sich als versendet erfassen."""
    message_id: Mapped[str | None] = mapped_column(String(255))
    pdf_archiv: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    """Mahnschreiben: das tatsächlich versendete PDF (Rechnungen archivieren an der Rechnung)."""
    benutzer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("benutzer.id", ondelete="SET NULL")
    )

    auftrag: Mapped[Auftrag] = relationship(
        back_populates="versandauftraege",
        foreign_keys=[auftrag_id],
        primaryjoin="Versandauftrag.auftrag_id == Auftrag.id",
        lazy="joined",
    )
    rechnung: Mapped[Rechnung | None] = relationship(
        back_populates="versandauftraege",
        foreign_keys=[rechnung_id],
        primaryjoin="Versandauftrag.rechnung_id == Rechnung.id",
        lazy="joined",
    )


class VersandFaellig(Base):
    """Warteschlange für den Worker – bewusst ohne Row-Level-Security und ohne Inhalte.

    Der Worker muss fällige E-Mails aller Praxen finden, ohne RLS auszuhebeln. Deshalb steht
    hier nur, *welcher* Versandauftrag *wann* fällig ist und zu welchem Mandanten er gehört. Die
    eigentlichen Daten lädt der Worker anschließend im Kontext dieses Mandanten.
    """

    __tablename__ = "versand_faellig"

    versandauftrag_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("versandauftrag.id", ondelete="CASCADE"), primary_key=True
    )
    mandant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mandant.id", ondelete="CASCADE"))
    faellig_ab: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    in_arbeit: Mapped[bool] = mapped_column(default=False, server_default="false")
    """Gesetzt, während der Worker versendet. `faellig_ab` ist dann die Frist, nach der ein
    abgebrochener Versand als „unklar“ gilt – er wird nie automatisch wiederholt."""


class TlsModus(StrEnum):
    STARTTLS = "starttls"
    SSL = "ssl"


class BuchungFaellig(Base):
    """Warteschlange für Buchungen – wie `versand_faellig` bewusst ohne RLS und ohne Inhalte."""

    __tablename__ = "buchung_faellig"

    zahlung_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("zahlung.id", ondelete="CASCADE"), primary_key=True
    )
    mandant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mandant.id", ondelete="CASCADE"))
    faellig_ab: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AnfrageFaellig(Base):
    """Geplante Anfrage zur Beauftragung – wie `versand_faellig` ohne RLS und ohne Inhalte. Der
    Worker bündelt alle fälligen Fälle eines Instituts zu einer Mail (ADR 0010)."""

    __tablename__ = "anfrage_faellig"

    auftrag_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("auftrag.id", ondelete="CASCADE"), primary_key=True
    )
    mandant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mandant.id", ondelete="CASCADE"))
    faellig_ab: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fehler: Mapped[str | None] = mapped_column(Text)
    """Letzter Fehlschlag (z. B. keine E-Mail-Adresse, Mailserver nicht erreichbar)."""


class ActualEinstellungen(Zeitstempel, Base):
    """Zugang zu Actual Budget je Praxis und wie Zahlungseingänge gebucht werden.
    Passwörter liegen verschlüsselt in der Datenbank."""

    __tablename__ = "actual_einstellungen"

    mandant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mandant.id", ondelete="CASCADE"), primary_key=True
    )
    aktiv: Mapped[bool] = mapped_column(default=True)
    server_url: Mapped[str] = mapped_column(String(255))
    passwort_verschluesselt: Mapped[str] = mapped_column(Text)
    datei: Mapped[str] = mapped_column(String(255))
    """Name der Budget-Datei in Actual."""
    datei_passwort_verschluesselt: Mapped[str | None] = mapped_column(Text)
    """Nur bei Ende-zu-Ende-verschlüsselten Budget-Dateien."""
    konto: Mapped[str] = mapped_column(String(255))
    empfaenger: Mapped[str] = mapped_column(String(100), server_default="Leichenschau")
    rest_kategorie: Mapped[str] = mapped_column(String(255))
    aufteilung: Mapped[list[dict[str, str]]] = mapped_column(JSONB, server_default="[]")
    """[{"kategorie": "Steuer '{jj}", "prozent": "40"}, …] – siehe domain/buchung.py"""


class MailEinstellungen(Zeitstempel, Base):
    """SMTP-Zugang je Praxis. Das Passwort liegt verschlüsselt in der Datenbank."""

    __tablename__ = "mail_einstellungen"

    mandant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mandant.id", ondelete="CASCADE"), primary_key=True
    )
    smtp_host: Mapped[str] = mapped_column(String(255))
    smtp_port: Mapped[int]
    tls: Mapped[TlsModus] = mapped_column(_enum(TlsModus), default=TlsModus.STARTTLS)
    zertifikat_pruefen: Mapped[bool] = mapped_column(default=True)
    """Aus nur für lokale Brücken mit selbstsigniertem Zertifikat (z. B. Proton Mail Bridge)."""
    benutzer: Mapped[str] = mapped_column(String(255))
    passwort_verschluesselt: Mapped[str] = mapped_column(Text)
    absender: Mapped[str] = mapped_column(String(254))
