# SIPOP Priepustky

Webová aplikácia, ktorá nahrádza papierové priepustky a evidenciu prítomnosti na internáte SIPOP.
Maturitná práca 2026/27.

- **Žiak** (mobil): požiada o priepustku, nahlási odchod domov, vidí svoj stav, priepustky a kolektívky.
- **Vychovávateľ** (mobil aj PC): schvaľuje priepustky, vidí prítomnosť skupiny, robí večernú kontrolu, suplovanie, kolektívky.
- **Vrátnik** (PC): prezenčka, tlačidlá Odišiel / Prišiel, upozornenia na meškania a nezhody.
- **Zborovňa** (spoločné PC): súhrn dňa, zmena stavu žiaka, suplovanie, export do PDF a Excelu.

Dokumentácia: [architektúra](docs/architektura.md), [dátový model](docs/datovy-model.md), [denník rozhodnutí](docs/DENNIK.md), [pokrytie testami](docs/pokrytie-testov.md), screenshoty v `docs/screens/`.

## Požiadavky (Windows)

- Python 3.12+ – https://www.python.org/downloads/
- Git
- PostgreSQL 16 – `winget install PostgreSQL.PostgreSQL.16`

## Inštalácia (PowerShell)

Virtuálne prostredie je **mimo OneDrive** (OneDrive zamyká súbory a cesta obsahuje diakritiku):

```powershell
cd "C:\Users\loser\OneDrive\Počítač\Maturita\maturitna_praca"
python -m venv "$env:LOCALAPPDATA\sipop-venv"
& "$env:LOCALAPPDATA\sipop-venv\Scripts\Activate.ps1"
pip install -r requirements.txt
```

Aktivácia v každom novom termináli (`PYTHONUTF8` zapne správnu diakritiku vo výpisoch):

```powershell
& "$env:LOCALAPPDATA\sipop-venv\Scripts\Activate.ps1"
$env:PYTHONUTF8 = 1
```

### Databáza

V `psql` ako používateľ `postgres` (heslo si zvoľ):

```sql
CREATE ROLE sipop_app LOGIN PASSWORD 'tvoje-heslo' NOSUPERUSER NOCREATEROLE CREATEDB;
CREATE DATABASE sipop OWNER sipop_app ENCODING 'UTF8' TEMPLATE template0;
```

`CREATEDB` je potrebné len na to, aby si testy mohli vytvoriť dočasnú databázu.

### Nastavenia (.env)

Skopíruj `.env.example` na `.env` a doplň heslo k databáze a `SECRET_KEY`. Súbor `.env` sa **nikdy necommituje**.
Kľúče pre Web Push vygeneruje príkaz (zapíše ich rovno do `.env`):

```powershell
python manage.py generate_vapid
```

## Spustenie

```powershell
python manage.py migrate
python manage.py createcachetable  # zámok po zlých heslách
python manage.py seed_demo      # ukážkové dáta (len pri DEBUG=True)
python manage.py runserver
```

Aplikácia beží na http://127.0.0.1:8000/. Na mobile v rovnakej sieti ju možno „pridať na plochu" (PWA).

### Demo používatelia (heslo všetkých: `demo1234`)

| Rola | Používateľ |
|---|---|
| Žiak | `ziak01` … `ziak20` |
| Vychovávateľ | `novakova` (1. skupina), `horvath` (2.), `kralova` (3.), `benko` (bez skupiny – voľný zástup) |
| Vrátnik | `vratnik` |
| Zborovňa | `zborovna` (potom si vyber meno vychovávateľa) |
| Administrátor | `admin` (aj http://127.0.0.1:8000/admin/) |

## Testy a kontrola kódu

```powershell
pytest                 # 286 testov
ruff check .
ruff format --check .
pyright
```

Preklik celého toku v prehliadači so screenshotmi (server musí bežať, DB naplnená `seed_demo`):

```powershell
pip install playwright
python -m playwright install chromium
python scripts/walkthrough.py
python scripts/audit_screens.py audit-out   # každá stránka každej roly v 5 šírkach, myš aj dotyk
```

## Štruktúra

```text
accounts/       používatelia, skupiny, žiaci, suplovanie
passes/         priepustky, odchody domov
attendance/     stav žiaka (StatusEvent), prezenčka, večerná kontrola
events/         kolektívky a akcie
notifications/  upozornenia, e-mail, Web Push
core/           oprávnenia, zborovňa, audit, export, PWA, URL podľa rolí
templates/      HTML šablóny (súbory s _ sú HTMX partials)
static/         CSS, JS, ikony
tests/          pytest testy
docs/           dokumentácia a screenshoty
scripts/        preklik (Playwright), generovanie ikon
```
