# SIPOP Priepustky – implementačný plán

> **Pre agentov:** Pracuj natívne podľa superpowers:executing-plans. Vždy pokračuj od prvého nezaškrtnutého kroku. Každá úloha: test najprv → kód → `ruff check . --fix` → `ruff format .` → `pytest` → commit → zaškrtnúť.

**Cieľ:** Webová aplikácia, ktorá nahrádza papierové priepustky a evidenciu prítomnosti na internáte SIPOP.

**Architektúra:** Django monolit, server renderuje HTML, HTMX vymieňa časti stránky. Biznis logika len v `*/services.py`, oprávnenia len v `core/permissions.py`. Stav žiaka = posledný `StatusEvent`.

**Tech:** Python 3.12, Django 5.2 LTS, PostgreSQL 16, HTMX 2, pytest-django, ruff, pyright, django-environ, openpyxl, reportlab, pywebpush.

**Spec:** `docs/KONTEXT.md`, dátový model `docs/datovy-model.md`, rozhodnutia `docs/DENNIK.md`.

## Globálne obmedzenia

- Kód, názvy, commity po anglicky; texty UI po slovensky s diakritikou.
- Akcent `#1f4e8c`, tlačidlá min. 44 px, mobil first (žiak, vychovávateľ), desktop (vrátnik, zborovňa).
- `TIME_ZONE = "Europe/Bratislava"`, `USE_TZ = True`, `LANGUAGE_CODE = "sk"`.
- Zmena stavu žiaka iba cez `attendance.services.change_status()` (vytvorí `StatusEvent`).
- Mimo okien 16:00–18:00 a po 20:00 sa priepustka len upozorní, nikdy neblokuje. „Ešte neplatí" nič neblokuje.
- Každú zmenu zo zborovne zapísať do `AuditLog` s menom vybraného vychovávateľa.
- Žiadne nové knižnice bez zápisu do DENNIK. Bez Factory Boy – testovacie dáta cez helpery v `tests/factories.py`.
- venv: `%LOCALAPPDATA%\sipop-venv`.

## Review Focus (riziká, ktoré musia mať test)

1. Vychovávateľ sa pokúsi schváliť/zmeniť žiaka cudzej skupiny priamym POST → 403 (test v Task 1.3).
2. Zástup po skončení `valid_to` stratí prístup; zástup počas vlastnej neprítomnosti nemá prístup (Task 3.1).
3. Priepustka s „do" ≤ „od" → chyba formulára; priepustka mimo okien → len varovanie (Task 1.2).
4. Dvojité odoslanie večernej kontroly tej istej skupiny v ten istý deň → druhé sa odmietne (unique), nie duplicita (Task 2.1).
5. Žiak bez akéhokoľvek `StatusEvent` → stav `in_dorm` (predvolený), nie chyba (Task 0.4).

---

## FÁZA 0 – Prostredie, dokumentácia, kostra

- [x] **0.1** Prostredie: Python 3.12, Git, Node, PostgreSQL 16 (winget), venv mimo OneDrive, DB `sipop` + rola `sipop_app`, `.env`, `.gitignore`, `git init`.
- [x] **0.2** Pluginy (project scope) + pyright + 5 skills z kjnez/claude-code-django do `.claude/skills/`.
- [x] **0.3** `docs/KONTEXT.md`, `CLAUDE.md` (≤ 80 riadkov), `.claude/settings.json` (allow/deny), `docs/PLAN.md`, `docs/datovy-model.md`, `docs/DENNIK.md`, `README.md`, súkromný GitHub repozitár + prvý push.
- [x] **0.4** Kostra Django: `config/` (settings cez django-environ), apps `accounts, passes, attendance, events, notifications, core`, `pyproject.toml` (ruff, pytest, pyright), `requirements.txt`.
  - Modely: `accounts.User(role)`, `Group`, `Room`, `Student`; `attendance.StatusEvent`; `core.AuditLog`.
  - Test `tests/test_models.py`: `student.current_status == "in_dorm"` bez eventov; po `change_status(student, "home", by=user, source="educator")` je `"home"`.
  - Produkuje: `attendance.services.change_status(student, status, *, by, source, reason="", pass_obj=None, home_departure=None, acting_educator=None) -> StatusEvent`, `Student.current_status` (property), `core.audit.log_action(actor, action, target, *, acting_educator=None, details=None) -> AuditLog`.
- [x] **0.5** Zvyšné modely (Pass, HomeDeparture, Coverage, Absence, PreferredSubstitute, AttendanceCheck, AttendanceEntry, Event, Notification, PushSubscription), registrácia v admine, migrácie. Test: `makemigrations --check` bez zmien, admin stránky vracajú 200 pre superusera.
- [x] **0.6** Príkaz `seed_demo`: 3 skupiny, 20 žiakov, 4 vychovávatelia (jeden bez skupiny), vrátnik, zborovňa, admin, ukážkové priepustky. Idempotentný. Test: dvakrát spustený → rovnaké počty.

## FÁZA 1 – Jadro

- [x] **1.1** `core/permissions.py` + prihlásenie a presmerovanie podľa roly.
  - Produkuje: `managed_groups(user, at=None) -> QuerySet[Group]`, `can_manage_student(user, student, at=None) -> bool`, `can_view_all_students(user) -> bool`, dekorátor `role_required(*roles)`.
  - Testy: vychovávateľ spravuje vlastnú skupinu, nie cudziu; zborovňa/admin spravujú všetko; `/` presmeruje žiaka na `student:home`, vychovávateľa na `educator:overview`, vrátnika na `gate:board`, zborovňu na `staffroom:select`.
- [x] **1.2** Žiak: domov (stav + najbližšia priepustka), nová priepustka, odchod domov, moje priepustky.
  - `passes.services`: `create_pass(student, *, valid_from, valid_to, destination, note, created_by) -> Pass` (vychovávateľ/zborovňa ⇒ rovno `approved`), `pass_outside_windows(valid_from, valid_to) -> bool`, `report_home_departure(student, *, leave_date, return_date, note, created_by) -> HomeDeparture`.
  - Testy: „do" ≤ „od" → chyba; priepustka 10:00–11:00 → uloží sa + varovanie; žiak nevidí cudzie priepustky.
- [x] **1.3** Vychovávateľ: prehľad skupiny (výber skupiny, banner suplovania, počty, žiadosti, zoznam žiakov), schváliť/zamietnuť s dôvodom (HTMX), vytvoriť priepustku, nastaviť doma.
  - `approve_pass(pass_obj, *, by, reason="")`, `reject_pass(pass_obj, *, by, reason="")`, `set_home(student, *, by, reason="", acting_educator=None)`.
  - Testy: schválenie cudzej skupiny → 403; zamietnutie uloží dôvod; HTMX požiadavka vráti partial.
- [x] **1.4** Vrátnik: prezenčka (filter stavu, hľadanie), Odišiel/Prišiel (HTMX), „Ešte neplatí", panel nezhôd a meškaní.
  - `attendance.services`: `gate_departure(student, *, by, now=None) -> tuple[StatusEvent, bool]` (bool = „ešte neplatí"), `gate_arrival(student, *, by)`, `detect_alerts(now=None) -> list[StatusEvent]` (late = na priepustke po `valid_to`; mismatch = schválená platná priepustka, ale `in_dorm`), `active_pass(student, now) -> Pass | None`.
  - Testy: odchod pred `valid_from` vráti varovanie a aj tak zapíše `on_pass`; vypršaná priepustka → `late`; `detect_alerts` je idempotentný.
- [x] **1.5** Playwright preklik žiak → vychovávateľ → vrátnik, screenshoty `docs/screens/`, zápis do DENNIK, push.

## FÁZA 2 – Večerná kontrola, zborovňa, export

- [x] **2.1** Večerná kontrola: formulár pre skupinu (predvyplnené doma/na priepustke), odoslanie = snapshot.
  - `attendance.services.prefill_check(group, date) -> list[dict]`, `submit_check(group, date, results: dict[int, str], *, by) -> AttendanceCheck`.
  - Testy: snapshot sa nezmení po úprave priepustky; druhé odoslanie toho istého dňa → chyba; cudzia skupina → 403.
- [x] **2.2** Zborovňa: výber vychovávateľa (+PIN), auto-zamknutie po nečinnosti (`STAFFROOM_LOCK_MINUTES = 5`), tlačidlo Uzamknúť, súhrn kontroly po skupinách, zoznam priepustiek dňa, zmena stavu žiaka, AuditLog.
  - `core.staffroom`: `select_educator(request, educator, pin)`, `get_acting_educator(request) -> User | None`, middleware `StaffroomLockMiddleware`.
  - `attendance.services.daily_summary(date) -> dict` (riadky po skupinách + spolu).
  - Testy: bez výberu → presmerovanie na výber; po 6 min nečinnosti zamknuté; zlý PIN odmietnutý; zmena stavu zapíše AuditLog s `acting_educator`.
- [x] **2.3** Export dňa: `core/exports.py` → `export_day_xlsx(date) -> bytes`, `export_day_pdf(date) -> bytes` (reportlab + TTF s diakritikou).
  - Testy: Excel má v súhrne správne čísla; PDF začína `%PDF` a obsahuje meno žiaka.
- [x] **2.4** Zápis do DENNIK, push.

## FÁZA 3 – Suplovanie, kolektívky, notifikácie, PWA

- [x] **3.1** Suplovanie: manuálny zástup (z ľubovoľnej skupiny), preferovaní zástupovia, neprítomnosť (zadá sám/zborovňa/admin) → auto-pridelenie, zmena pridelenia zborovňou, audit.
  - `accounts.services`: `create_coverage(group, grantee, valid_from, valid_to, *, by, source) -> Coverage`, `create_absence(educator, start, end, *, by, note="") -> tuple[Absence, list[Coverage]]`, `pick_substitute(educator, start, end) -> User | None`, `reassign_coverage(coverage, grantee, *, by)`.
  - Testy: zástup z cudzej skupiny; preferované poradie; nikto nesuplje počas vlastnej neprítomnosti; rovnomerné rozdelenie (najmenej skupín, pri zhode abecedne); po konci obdobia prístup zanikne; audit.
- [x] **3.2** Kolektívky a akcie: CRUD pre vychovávateľa (len svoje/suplované skupiny), zoznam pre žiaka. Test: žiak vidí len akcie svojej skupiny.
- [x] **3.3** Notifikácie: `notifications.services.notify(user, title, body, url="") -> Notification` (DB + e-mail + Web Push). Spúšťače: nová žiadosť → vychovávateľ (+ zástupy), schválená/zamietnutá → žiak, kolektívka → žiaci, zástup → zástup + chýbajúci. Push endpoint subscribe. Testy s `mailoutbox` a mockom `webpush`.
- [x] **3.4** PWA: `manifest.webmanifest`, ikony, `/sw.js` (cache statiky + offline stránka). Test: manifest a sw vracajú 200 so správnym content-type.
- [x] **3.5** Bezpečnostná kontrola (security-guidance, `manage.py check --deploy`), opravy, DENNIK, push.

## FÁZA 4 – Dokončenie (až po fázach 0–3)

- [x] **4.1** README, `docs/architektura.md`, prehľad pokrytia testami.
- [x] **4.2** Upratanie kódu, finálny code review (oprávnenia, StatusEvent), push.

## FÁZA 5 – Kontrola kvality (2026-11-13)

- [x] **5.1** Baseline (ruff, pytest, preklik), funkčná kontrola po rolách, regresné testy `tests/test_quality_pass.py`, matica rola × adresa `tests/test_permission_matrix.py`.
- [x] **5.2** Úplnosť navigácie (odhlásenie a upozornenia všade, menu admina, chybové stránky), prázdne stavy.
- [x] **5.3** Doladenie dizajnu (dotykové plochy, kontrast, focus), audit `scripts/audit_screens.py`, zápis do DENNIK, push.
