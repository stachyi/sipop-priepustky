# SIPOP Priepustky

Webová aplikácia, ktorá nahrádza papierové priepustky a evidenciu prítomnosti na internáte SIPOP.
Maturitná práca 2026/27.

## Požiadavky (Windows)

- Python 3.12+, Git, PostgreSQL 16 (`winget install PostgreSQL.PostgreSQL.16`)

## Inštalácia (PowerShell)

Virtuálne prostredie je **mimo OneDrive** (OneDrive zamyká súbory a cesta obsahuje diakritiku):

```powershell
python -m venv "$env:LOCALAPPDATA\sipop-venv"
& "$env:LOCALAPPDATA\sipop-venv\Scripts\Activate.ps1"
pip install -r requirements.txt
```

Aktivácia v každom novom termináli (PYTHONUTF8 zapne správnu diakritiku vo výpisoch):

```powershell
& "$env:LOCALAPPDATA\sipop-venv\Scripts\Activate.ps1"
$env:PYTHONUTF8 = 1
```

Skopíruj `.env.example` na `.env` a doplň heslo k databáze a `SECRET_KEY`.

## Spustenie

```powershell
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Aplikácia beží na http://127.0.0.1:8000/.

## Testy a kontrola kódu

```powershell
pytest
ruff check .
ruff format --check .
pyright
```
