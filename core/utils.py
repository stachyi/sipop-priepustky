"""Drobné pomocné funkcie pre views."""

from django.core.paginator import Page, Paginator

PER_PAGE = 30


def page_of(request, items, per_page: int = PER_PAGE) -> Page:
    """Jedna strana dlhého zoznamu podľa ?strana=N.

    Nezmyselné číslo strany (text, 0, 999) nevráti chybu – get_page ukáže prvú alebo poslednú.
    """
    return Paginator(items, per_page).get_page(request.GET.get("strana"))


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
