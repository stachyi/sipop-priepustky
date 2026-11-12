"""Preklik hlavného toku cez Playwright a screenshoty do docs/screens/.

Použitie (server musí bežať na http://127.0.0.1:8000 a DB musí byť naplnená cez seed_demo):
    python scripts/walkthrough.py
"""

from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screens"
PASSWORD = "demo1234"
MOBILE = {"width": 390, "height": 844}
DESKTOP = {"width": 1366, "height": 900}
DESTINATION = f"Knižnica (test {datetime.now():%H%M%S})"


def login(page: Page, username: str) -> None:
    page.goto(f"{BASE}/prihlasenie/")
    page.fill("#id_username", username)
    page.fill("#id_password", PASSWORD)
    page.click("button[type=submit]")


def shot(page: Page, name: str) -> None:
    page.screenshot(path=OUT / f"{name}.png", full_page=True)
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
    day, t_from, t_to = pass_times()
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # 0) prihlásenie
        page = browser.new_page(viewport=MOBILE)
        page.goto(f"{BASE}/prihlasenie/")
        shot(page, "00-prihlasenie")

        # 1) žiak požiada o priepustku
        login(page, "ziak01")
        expect(page.get_by_role("heading", name="Ahoj, Adam")).to_be_visible()
        shot(page, "01-ziak-domov")
        page.click("text=Požiadať o priepustku")
        page.fill("#id_day", day)
        page.fill("#id_time_from", t_from)
        page.fill("#id_time_to", t_to)
        page.fill("#id_destination", DESTINATION)
        shot(page, "02-ziak-nova-priepustka")
        page.click("text=Odoslať žiadosť")
        expect(page.get_by_text(DESTINATION)).to_be_visible()
        shot(page, "03-ziak-moje-priepustky")
        page.close()

        # 2) vychovávateľ ju schváli (mobil aj desktop)
        page = browser.new_page(viewport=MOBILE)
        login(page, "novakova")
        expect(page.get_by_text(DESTINATION)).to_be_visible()
        shot(page, "04-vychovavatel-prehlad-mobil")
        slip = page.locator("article.slip", has_text=DESTINATION)
        slip.get_by_role("button", name="Schváliť").click()
        expect(slip.get_by_text("Schválená")).to_be_visible()
        shot(page, "05-vychovavatel-schvalene")
        page.set_viewport_size(DESKTOP)
        page.reload()
        shot(page, "06-vychovavatel-prehlad-desktop")
        page.close()

        # 3) vrátnik zaznamená odchod
        page = browser.new_page(viewport=DESKTOP)
        login(page, "vratnik")
        expect(page.get_by_role("heading", name="Prezenčka")).to_be_visible()
        shot(page, "07-vratnik-prezencka")
        page.fill("#q", "Baláž")
        row = page.locator("tr", has_text="Baláž Adam")
        expect(page.locator("#gate-rows tr")).to_have_count(1)  # počká na filter
        row.get_by_role("button", name="Odišiel").click()
        expect(row.get_by_text("Na priepustke")).to_be_visible()
        shot(page, "08-vratnik-odisiel")
        row.get_by_role("button", name="Prišiel").click()
        expect(row.get_by_text("Na internáte")).to_be_visible()
        page.close()

        # 4) večerná kontrola (len zobrazenie, aby sa skript dal spúšťať opakovane)
        page = browser.new_page(viewport=MOBILE)
        login(page, "horvath")
        page.goto(f"{BASE}/vychovavatel/vecerna-kontrola/")
        expect(page.get_by_role("heading", name="Večerná kontrola")).to_be_visible()
        shot(page, "09-vychovavatel-vecerna-kontrola")
        page.close()

        # 5) zborovňa: výber mena, súhrn, zmena stavu, uzamknutie
        page = browser.new_page(viewport=DESKTOP)
        login(page, "zborovna")
        expect(page.get_by_role("heading", name="Kto pracuje v zborovni?")).to_be_visible()
        page.get_by_label("Nováková Jana").check()
        shot(page, "10-zborovna-vyber")
        page.get_by_role("button", name="Pokračovať").click()
        expect(page.get_by_text("Večerná kontrola po skupinách")).to_be_visible()
        shot(page, "11-zborovna-suhrn")
        page.get_by_role("link", name="Zmena stavu žiaka").click()
        page.get_by_role("link", name="Zmeniť stav").first.click()
        shot(page, "12-zborovna-zmena-stavu")
        page.get_by_role("button", name="Uzamknúť").click()
        expect(page.get_by_role("heading", name="Kto pracuje v zborovni?")).to_be_visible()
        page.close()

        browser.close()
    print("OK: ziak -> vychovavatel -> vratnik -> kontrola -> zborovna")


if __name__ == "__main__":
    main()
