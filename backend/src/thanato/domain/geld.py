from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def runde(betrag: Decimal) -> Decimal:
    """Kaufmännisch auf ganze Cent runden."""
    return betrag.quantize(CENT, rounding=ROUND_HALF_UP)


def formatiere_euro(betrag: Decimal) -> str:
    """Decimal('1234.5') → '1.234,50'"""
    text = f"{runde(betrag):,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")
