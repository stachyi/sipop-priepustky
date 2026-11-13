"""Preklik hlavného toku cez Playwright a screenshoty všetkých obrazoviek do docs/screens/.

Použitie (server musí bežať na http://127.0.0.1:8000 a DB musí byť naplnená cez seed_demo):
    python scripts/walkthrough.py
"""

from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import Browser, Page, expect, sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screens"
PASSWORD = "demo1234"
MOBILE = {"width": 390, "height": 844}
DESKTOP = {"width": 1366, "height": 900}
DESTINATION = f"Knižnica (test {datetime.now():%H%M%S})"


def open_as(browser: Browser, username: str, viewport: dict) -> Page:
    page = browser.new_page(viewport=viewport)
    page.goto(f"{BASE}/prihlasenie/")
    page.fill("#id_username", username)
    page.fill("#id_password", PASSWORD)
    page.click("button[type=submit]")
    return page


def shot(page: Page, name: str) -> None:
    """Screenshot celej stránky. Okno sa natiahne na výšku obsahu, aby pevné prvky
    (spodná lišta, bočné menu) boli na snímke tam, kde ich vidí používateľ."""
    size = page.viewport_size or DESKTOP
    height = page.evaluate("document.documentElement.scrollHeight")
    page.set_viewport_size({"width": size["width"], "height": max(height, size["height"])})
    page.screenshot(path=OUT / f"{name}.png")
    page.set_viewport_size(size)
    print("screenshot", name)


def pass_times() -> tuple[str, str, str]:
    """Priepustka o 30 min od teraz (aby vrátnik videl „Ešte neplatí"), trvá 90 min."""
    start = (datetime.now() + timedelta(minutes=30)).replace(second=0, microsecond=0)
    if (start + timedelta(minutes=90)).date() != start.date():
        start = (start + timedelta(days=1)).replace(hour=16, minute=0)
    end = start + timedelta(minutes=90)
    return start.strftime("%Y-%m-%d"), start.strftime("%H:%M"), end.strftime("%H:%M")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    day, t_from, t_to = pass_times()
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # 0) prihlásenie
        page = browser.new_page(viewport=MOBILE)
        page.goto(f"{BASE}/prihlasenie/")
        shot(page, "00-prihlasenie")
        page.close()

        # 1) žiak: domov, nová priepustka, odchod domov, profil
        page = open_as(browser, "ziak01", MOBILE)
        expect(page.get_by_role("heading", name="Ahoj, Adam")).to_be_visible()
        shot(page, "01-ziak-domov")
        page.get_by_role("link", name="Nová priepustka").first.click()
        page.fill("#id_day", day)
        page.fill("#id_time_from", t_from)
        page.fill("#id_time_to", t_to)
        page.fill("#id_destination", DESTINATION)
        shot(page, "02-ziak-nova-priepustka")
        page.get_by_role("button", name="Odoslať vychovávateľovi").click()
        expect(page.get_by_text(DESTINATION)).to_be_visible()
        shot(page, "03-ziak-priepustky")
        page.goto(f"{BASE}/ziak/odchod-domov/")
        shot(page, "04-ziak-odchod-domov")
        page.goto(f"{BASE}/ziak/profil/")
        shot(page, "05-ziak-profil")
        page.close()

        # 2) vychovávateľ: schváli žiadosť (desktop), mobil prehľad, kontrola, viac
        page = open_as(browser, "novakova", DESKTOP)
        row = page.locator("article", has_text=DESTINATION)
        expect(row).to_be_visible()
        shot(page, "06-vychovavatel-prehlad-desktop")
        row.get_by_role("button", name="Schváliť").click()
        expect(
            page.locator("article", has_text=DESTINATION).get_by_text("Schválená")
        ).to_be_visible()
        page.goto(f"{BASE}/vychovavatel/vecerna-kontrola/")
        shot(page, "07-vychovavatel-kontrola-desktop")
        page.goto(f"{BASE}/vychovavatel/priepustky/")
        shot(page, "08-vychovavatel-priepustky-desktop")
        page.goto(f"{BASE}/vychovavatel/viac/")
        shot(page, "09-vychovavatel-suplovanie-desktop")
        page.goto(f"{BASE}/vychovavatel/viac/akcie/")
        shot(page, "10-vychovavatel-kolektivky-desktop")
        page.set_viewport_size(MOBILE)
        page.goto(f"{BASE}/vychovavatel/")
        shot(page, "11-vychovavatel-prehlad-mobil")
        page.goto(f"{BASE}/vychovavatel/vecerna-kontrola/")
        page.locator(".seg label", has_text="Prítomný").first.click()
        shot(page, "12-vychovavatel-kontrola-mobil")
        page.goto(f"{BASE}/vychovavatel/viac/")
        shot(page, "13-vychovavatel-viac-mobil")
        page.close()

        # 3) vrátnik: odchod a príchod
        page = open_as(browser, "vratnik", DESKTOP)
        expect(page.get_by_role("heading", name="Vrátnica")).to_be_visible()
        shot(page, "14-vratnik-prezencka")
        page.fill("#q", "Baláž")
        expect(page.locator("#gate-rows tr")).to_have_count(1)  # počká na filter
        row = page.locator("#gate-rows tr", has_text="Baláž Adam")
        row.get_by_role("button", name="Odišiel").click()
        expect(row.get_by_text("Na priepustke")).to_be_visible()
        # počty v záložkách sa obnovia bez znovunačítania stránky
        expect(page.locator("#gate-tabs")).to_contain_text("Na priepustke 1")
        shot(page, "15-vratnik-odisiel")
        row.get_by_role("button", name="Prišiel").click()
        expect(row.get_by_text("Na internáte")).to_be_visible()
        page.close()

        # 4) zborovňa: výber mena, súhrn, suplovanie, uzamknutie
        page = open_as(browser, "zborovna", DESKTOP)
        expect(page.get_by_role("heading", name="Kto pracuje v zborovni?")).to_be_visible()
        page.get_by_label("Nováková Jana").check()
        shot(page, "16-zborovna-vyber")
        page.get_by_role("button", name="Pokračovať").click()
        expect(page.get_by_role("heading", name="Súhrn večernej kontroly")).to_be_visible()
        shot(page, "17-zborovna-suhrn")
        page.get_by_role("link", name="Suplovanie").click()
        shot(page, "18-zborovna-suplovanie")
        page.get_by_role("button", name="Uzamknúť obrazovku").click()
        expect(page.get_by_role("heading", name="Kto pracuje v zborovni?")).to_be_visible()
        page.close()

        browser.close()
    print("OK: ziak -> vychovavatel -> vratnik -> zborovna")


if __name__ == "__main__":
    main()
