"""Kedy a komu sa posiela upozornenie. Doplní sa vo fáze 3."""


def pass_requested(pass_obj) -> None:
    """Nová žiadosť o priepustku → vychovávateľ skupiny (a zástupy)."""


def pass_decided(pass_obj) -> None:
    """Schválená/zamietnutá priepustka → žiak."""


def coverage_assigned(coverage) -> None:
    """Pridelený zástup -> zástup aj vychovávateľ skupiny."""


def event_created(event) -> None:
    """Nová kolektívka/akcia -> žiaci skupín."""
