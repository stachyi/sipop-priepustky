# SIPOP Priepustky – pravidlá pre Claude Code

Webová aplikácia nahrádzajúca papierové priepustky na internáte SIPOP (maturitná práca 2026/27).
Plné zadanie: `docs/KONTEXT.md`. Plán: `docs/PLAN.md`. Rozhodnutia: `docs/DENNIK.md`. Model: `docs/datovy-model.md`.

## Začiatok každej relácie
1. Prečítaj `docs/PLAN.md` a pokračuj od prvého nezaškrtnutého kroku.
2. Komunikuj po slovensky. Kód, názvy, commity po anglicky. UI texty po slovensky s diakritikou.

## Pracovný cyklus (každý krok)
1. Test najprv (TDD), potom kód.
2. `ruff check . --fix` → `ruff format .` → `pytest`.
3. Zelené → malý commit (anglicky) → zaškrtni krok v `docs/PLAN.md`.
4. Koniec fázy: zápis do `docs/DENNIK.md`, zhrnutie 5 riadkov, `git push origin main`.
Pýtaj sa len pri: heslo/admin práva/osobný údaj, rozpor so zadaním, riziko straty dát.

## Prostredie (Windows, PowerShell)
- venv: `& "$env:LOCALAPPDATA\sipop-venv\Scripts\Activate.ps1"` (mimo OneDrive).
- DB: PostgreSQL 16, databáza `sipop`, používateľ `sipop_app`; pripojenie v `.env` (`DATABASE_URL`).
- `.env` nikdy nečítaj, nevypisuj ani necommituj. Nikdy `git push --force`.
- PDF = `reportlab`, Excel = `openpyxl` (WeasyPrint nie).

## Architektúra
- Apps: `accounts` (User s rolou, Group, Room, Student, Coverage, Absence, PreferredSubstitute),
  `passes` (Pass, HomeDeparture), `attendance` (StatusEvent, AttendanceCheck/Entry),
  `events` (kolektívky, akcie), `notifications` (Notification, PushSubscription, e-mail, push),
  `core` (permissions, AuditLog, zborovňa, exporty, PWA).
- Biznis logika iba v `<app>/services.py`. Views sú tenké.
- Oprávnenia iba v `core/permissions.py` (`managed_groups`, `can_manage_student`, ...).
- Role: `student`, `educator`, `gatekeeper`, `staffroom`, `admin`.

## Nemenné pravidlá domény
- Stav žiaka (`in_dorm`, `on_pass`, `home`, `late`, `mismatch`) = posledný `StatusEvent`.
  Meniť iba cez `attendance.services.change_status()`. Nikdy neprepisovať bez eventu.
- Priepustka: `pending` → `approved` / `rejected` (dôvod nepovinný). Schválená ide hneď na vrátnicu.
- Okná 16:00–18:00 a po 20:00: mimo nich len upozorniť, nikdy neblokovať. „Ešte neplatí" neblokuje.
- Vychovávateľ mení len svoju skupinu + skupiny, ktoré práve supluje (`Coverage` s `valid_from/valid_to`).
- Nikto nesupluje počas vlastnej neprítomnosti, žiadne reťazenie.
- Zborovňa: spoločný účet, výber vychovávateľa (+PIN), auto-zamknutie; každá zmena do `AuditLog`
  s menom vybraného vychovávateľa.
- Večerná kontrola = snapshot (`AttendanceCheck` + `AttendanceEntry`), neskoršie zmeny ho nemenia.

## UI
- Django šablóny + HTMX (žiadny React/Vue). Partials s prefixom `_`.
- Vlastné CSS: tlačidlá `#1f4e8c`, značka z loga `#24315F` + `#E02736`, tlačidlá min. 44 px; mobil first,
  desktop pre vrátnika a zborovňu. Rozloženia v `templates/layouts/`, vizuálna špecifikácia = wireframy.
- Časová zóna `Europe/Bratislava`, `USE_TZ=True`, jazyk `sk`.

## Testy
- pytest + pytest-django, dáta cez `tests/factories.py` (bez Factory Boy).
- Príkaz: `pytest` (nastavenia v `pyproject.toml`).

## Knižnice
Django, psycopg, django-environ, pytest, pytest-django, ruff, pyright, openpyxl, reportlab, pywebpush.
Novú knižnicu pridaj len so zápisom dôvodu do `docs/DENNIK.md`.
