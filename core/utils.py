"""Drobné pomocné funkcie pre views."""


def int_or_none(value) -> int | None:
    """Číslo z parametra požiadavky (?group=3, skryté pole formulára).

    Čokoľvek iné než celé číslo v rozsahu ID (prázdne, text, „²“, obrovské číslo) dá None,
    takže dotaz nič nenájde a stránka vráti 404 alebo predvolený výber – nikdy chybu 500.
    """
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if 0 < number < 2**63 else None
