from thanato.domain.empfaenger import (
    AutomatischeWahl,
    EmpfaengerArt,
    InstitutRechnungen,
    Kontakt,
    automatische_wahl,
)

MIT_EMAIL = Kontakt(hat_email=True, hat_adresse=False)
MIT_POST = Kontakt(hat_email=False, hat_adresse=True)
OHNE = Kontakt(hat_email=False, hat_adresse=False)
INSTITUT = AutomatischeWahl(EmpfaengerArt.BESTATTUNGSINSTITUT)


def angehoerige(i: int) -> AutomatischeWahl:
    return AutomatischeWahl(EmpfaengerArt.ANGEHOERIGER, i)


def test_institut_hat_vorrang_wenn_es_rechnungen_annimmt() -> None:
    assert automatische_wahl(InstitutRechnungen.DIREKT, [MIT_EMAIL]) == INSTITUT
    assert automatische_wahl(InstitutRechnungen.WEITERLEITUNG, [MIT_EMAIL]) == INSTITUT


def test_institut_ohne_annahme_fuehrt_zu_angehoerigen() -> None:
    assert automatische_wahl(InstitutRechnungen.AN_ANGEHOERIGE, [MIT_EMAIL]) == angehoerige(0)


def test_angehoerige_mit_email_vor_postanschrift() -> None:
    assert automatische_wahl(None, [MIT_POST, OHNE, MIT_EMAIL]) == angehoerige(2)
    assert automatische_wahl(None, [OHNE, MIT_POST, MIT_POST]) == angehoerige(1)


def test_bei_mehreren_mit_email_die_erste() -> None:
    assert automatische_wahl(None, [MIT_EMAIL, MIT_EMAIL]) == angehoerige(0)


def test_niemand_erreichbar() -> None:
    assert automatische_wahl(None, []) is None
    assert automatische_wahl(InstitutRechnungen.AN_ANGEHOERIGE, [OHNE]) is None
