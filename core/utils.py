from django.core.paginator import Page, Paginator

PER_PAGE = 30


def page_of(request, items, per_page: int = PER_PAGE) -> Page:
    """Nezmyselne cislo strany nevrati chybu, get_page ukaze prvu alebo poslednu."""
    return Paginator(items, per_page).get_page(request.GET.get("strana"))


def int_or_none(value) -> int | None:
    """Cokolvek ine nez cele cislo v rozsahu ID da None, takze vysledok je 404 a nie 500."""
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if 0 < number < 2**63 else None
