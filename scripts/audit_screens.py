# ruff: noqa: E501 (dlhé riadky sú v JavaScripte pre prehliadač)
"""Audit obrazoviek: každá stránka každej roly v piatich šírkach, s myšou aj dotykom.

Zbiera chyby v konzole, HTTP odpovede >= 400, vodorovné pretekanie a (pri dotyku) ovládacie
prvky nižšie ako 44 px. Ku každej stránke uloží screenshot, aby sa dala skontrolovať aj očami.

Použitie (server beží na http://127.0.0.1:8000, DB naplnená cez seed_demo):
    python scripts/audit_screens.py [výstupný priečinok]

Výstup: <priečinok>/<šírka>-<mouse|touch>/<rola>-<stránka>.png a <priečinok>/report.json.
Service worker je v kontextoch zablokovaný, aby stará cache neskryla zmeny v CSS.
"""

import json
import re
import sys
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, sync_playwright

BASE = "http://127.0.0.1:8000"
PASSWORD = "demo1234"
WIDTHS = [360, 390, 768, 1024, 1366]
MIN_TAP = 44

# {student} a {student2} sa nahradia ID žiaka z vlastnej a z cudzej skupiny
PAGES = {
    "anon": [("prihlasenie", "/prihlasenie/"), ("offline", "/offline/")],
    "ziak01": [
        ("domov", "/ziak/"),
        ("nova-priepustka", "/ziak/priepustka/nova/"),
        ("odchod-domov", "/ziak/odchod-domov/"),
        ("priepustky", "/ziak/priepustky/"),
        ("akcie", "/ziak/akcie/"),
        ("profil", "/ziak/profil/"),
        ("upozornenia", "/upozornenia/"),
    ],
    "novakova": [
        ("prehlad", "/vychovavatel/"),
        ("prehlad-cudzia", "/vychovavatel/?group={group2}"),
        ("priepustky", "/vychovavatel/priepustky/"),
        ("priepustka-nova", "/vychovavatel/priepustky/nova/"),
        ("priepustka-ziakovi", "/vychovavatel/ziak/{student}/priepustka/"),
        ("doma", "/vychovavatel/ziak/{student}/doma/"),
        ("kontrola", "/vychovavatel/vecerna-kontrola/"),
        ("akcie", "/vychovavatel/viac/akcie/"),
        ("viac", "/vychovavatel/viac/"),
        ("zastup", "/vychovavatel/viac/zastup/"),
        ("nepritomnost", "/vychovavatel/viac/nepritomnost/"),
        ("preferovani", "/vychovavatel/viac/preferovani/"),
        ("upozornenia", "/upozornenia/"),
    ],
    "benko": [
        ("prehlad", "/vychovavatel/"),
        ("kontrola", "/vychovavatel/vecerna-kontrola/"),
        ("viac", "/vychovavatel/viac/"),
    ],  # fmt: skip
    "vratnik": [
        ("prezencka", "/vratnica/"),
        ("prezencka-doma", "/vratnica/?status=home"),
        ("prezencka-nikto", "/vratnica/?q=xyzxyz"),
        ("upozornenia", "/upozornenia/"),
    ],
    "zborovna": [
        ("vyber", "/zborovna/"),
        ("suhrn", "/zborovna/suhrn/"),
        ("ziaci", "/zborovna/ziaci/"),
        ("zmena-stavu", "/zborovna/ziak/{student}/stav/"),
        ("suplovanie", "/zborovna/suplovanie/"),
        ("nepritomnost", "/zborovna/suplovanie/nepritomnost/"),
        ("upozornenia", "/upozornenia/"),
    ],
    "admin": [
        ("prehlad", "/vychovavatel/"),
        ("kontrola", "/vychovavatel/vecerna-kontrola/"),
        ("vratnica", "/vratnica/"),
        ("upozornenia", "/upozornenia/"),
    ],
}

SMALL_TARGETS_JS = """(min) => {
  const out = [];
  const seen = new Set();
  for (const el of document.querySelectorAll('a, button, select, textarea, input:not([type=hidden])')) {
    // skryté rádiá/checkboxy merajú sa cez svoj label (segment, dlaždica)
    let box = el;
    if (el.matches('input[type=radio], input[type=checkbox]')) box = el.closest('label') || el;
    if (seen.has(box)) continue;
    seen.add(box);
    const r = box.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const style = getComputedStyle(box);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    if (r.height < min - 0.5 || r.width < min - 0.5) {
      const label = (box.innerText || box.getAttribute('aria-label') || box.name || box.id || '').trim();
      out.push(`${box.tagName.toLowerCase()}.${box.className || ''} "${label.slice(0, 40)}" ${Math.round(r.width)}x${Math.round(r.height)}`);
    }
  }
  return out;
}"""


def login(context: BrowserContext, username: str) -> Page:
    page = context.new_page()
    if username != "anon":
        page.goto(f"{BASE}/prihlasenie/")
        page.fill("#id_username", username)
        page.fill("#id_password", PASSWORD)
        page.click("button[type=submit]")
        page.wait_for_load_state("networkidle")
    if username == "zborovna":
        page.goto(f"{BASE}/zborovna/")
    return page


def discover_ids(context: BrowserContext) -> dict[str, str]:
    """ID žiaka z 1. skupiny a ID cudzej skupiny – z odkazov na prehľade vychovávateľa."""
    page = login(context, "novakova")
    html = page.content()
    student = re.search(r"/ziak/(\d+)/priepustka/", html)
    groups = re.findall(r'<option value="(\d+)"', html)
    page.close()
    context.clear_cookies()
    return {"student": student.group(1) if student else "1", "group2": groups[1] if groups else "2"}


def audit_page(page: Page, url: str, touch: bool) -> dict:
    console: list[str] = []
    failed: list[str] = []
    on_console = lambda m: console.append(m.text) if m.type == "error" else None  # noqa: E731
    on_response = lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None  # noqa: E731
    page.on("console", on_console)
    page.on("response", on_response)
    page.goto(url)
    page.wait_for_load_state("networkidle")
    overflow = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    small = page.evaluate(SMALL_TARGETS_JS, MIN_TAP) if touch else []
    page.remove_listener("console", on_console)
    page.remove_listener("response", on_response)
    return {"console": console, "http": failed, "overflow": overflow, "small": small}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "audit-out")
    out.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ids = discover_ids(browser.new_context(service_workers="block"))
        for width in WIDTHS:
            for touch in (False, True):
                mode = "touch" if touch else "mouse"
                folder = out / f"{width}-{mode}"
                folder.mkdir(exist_ok=True)
                for username, pages in PAGES.items():
                    context = browser.new_context(
                        viewport={"width": width, "height": 800},
                        has_touch=touch,
                        is_mobile=touch,
                        service_workers="block",
                    )
                    page = login(context, username)
                    for name, path in pages:
                        if username == "zborovna" and name == "suhrn":
                            # vyber meno – bez neho sú ostatné stránky zborovne zamknuté
                            page.goto(f"{BASE}/zborovna/")
                            page.locator(".pick label").first.click()
                            page.get_by_role("button", name="Pokračovať").click()
                            page.wait_for_load_state("networkidle")
                        result = audit_page(page, BASE + path.format(**ids), touch)
                        page.screenshot(path=folder / f"{username}-{name}.png", full_page=True)
                        if any(result.values()):
                            report[f"{width}-{mode}/{username}-{name}"] = {
                                k: v for k, v in result.items() if v
                            }
                    context.close()
                print("hotovo", width, mode)
        browser.close()
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"Stránok s nálezom: {len(report)} – pozri {out / 'report.json'}")


if __name__ == "__main__":
    main()
