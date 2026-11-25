import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thanato.db import Base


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
    bic: Mapped[str | None] = mapped_column(String(11))
    steuernummer: Mapped[str | None] = mapped_column(String(30))
