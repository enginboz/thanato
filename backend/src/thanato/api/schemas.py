"""Gemeinsame API-Schemas."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
OptText = Annotated[str | None, StringConstraints(strip_whitespace=True)]
Plz = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{5}$")]


class Modell(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class Adresse(Modell):
    strasse: Text = Field(max_length=120)
    hausnummer: Text = Field(max_length=20)
    plz: Plz
    ort: Text = Field(max_length=120)


class OptionaleAdresse(Modell):
    """Adresse, die ganz oder gar nicht angegeben wird."""

    strasse: OptText = Field(default=None, max_length=120)
    hausnummer: OptText = Field(default=None, max_length=20)
    plz: OptText = Field(default=None, pattern=r"^\d{5}$")
    ort: OptText = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _ganz_oder_gar_nicht(self) -> Self:
        for feld in ("strasse", "hausnummer", "plz", "ort"):
            if getattr(self, feld) == "":
                setattr(self, feld, None)
        teile = [self.strasse, self.hausnummer, self.plz, self.ort]
        if any(teile) and not all(teile):
            raise ValueError("Adresse bitte vollständig angeben (Straße, Hausnummer, PLZ, Ort)")
        return self


class Meldung(BaseModel):
    detail: str
