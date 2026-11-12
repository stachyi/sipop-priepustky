# Architektúra aplikácie SIPOP Priepustky

Podklad pre text maturitnej práce. Podrobné rozhodnutia a alternatívy sú v `docs/DENNIK.md`, dátový model v `docs/datovy-model.md`.

## 1. Prehľad

SIPOP Priepustky je webová aplikácia, ktorá nahrádza papierové priepustky a papierovú knihu prítomnosti na internáte. Je to **monolit v Djangu**: jeden server, jedna databáza (PostgreSQL), HTML stránky generuje server. Interaktivitu (tlačidlá bez znovunačítania stránky) pridáva knižnica **HTMX**, ktorá posiela bežné HTTP požiadavky a vymení len časť stránky.

```mermaid
flowchart LR
    subgraph Klienti
      Z[Žiak – mobil / PWA]
      V[Vychovávateľ – mobil aj PC]
      R[Vrátnik – PC]
      ZB[Zborovňa – spoločné PC]
    end
    subgraph Server[Django server]
      URL[core/urls.py<br>URL podľa rolí]
      VIEWS[views – tenké]
      PERM[core/permissions.py<br>kto čo smie]
      SERV[services.py<br>biznis logika]
      TPL[šablóny + HTMX partials]
    end
    DB[(PostgreSQL 16)]
    MAIL[E-mail]
    PUSH[Web Push služba prehliadača]

    Z & V & R & ZB -->|HTTPS| URL --> VIEWS
    VIEWS --> PERM
    VIEWS --> SERV --> DB
    VIEWS --> TPL
    SERV -->|po uložení| MAIL & PUSH
```

## 2. Vrstvy a zodpovednosti

| Vrstva | Kde | Čo robí | Čo nerobí |
|---|---|---|---|
| URL | `config/urls.py`, `core/urls.py` | priradí adresu k view; adresy sú rozdelené podľa rolí (`student`, `educator`, `gate`, `staffroom`) | – |
| View | `*/views.py` | prečíta požiadavku, overí oprávnenie, zavolá službu, vyrenderuje šablónu | neobsahuje pravidlá domény |
| Oprávnenia | `core/permissions.py` | jediné miesto pravidiel „kto smie konať za ktorú skupinu" | – |
| Služby | `*/services.py` | biznis pravidlá (vytvorenie priepustky, odchod na vrátnici, večerná kontrola, suplovanie) | nepracujú s HTTP |
| Modely | `*/models.py` | štruktúra dát, integritné obmedzenia v DB | – |
| Šablóny | `templates/` | HTML; súbory s `_` sú HTMX partials | žiadna logika rozhodovania |

Výhoda: biznis pravidlá sa dajú testovať bez prehliadača (väčšina zo 178 testov volá priamo služby) a každé pravidlo je na jednom mieste.

## 3. Aplikácie (Django apps)

| App | Obsah |
|---|---|
| `accounts` | používateľ s rolou, skupina, izba, žiak, suplovanie (`Coverage`), neprítomnosť, preferovaní zástupovia |
| `passes` | priepustka (`pending → approved / rejected`), odchod domov |
| `attendance` | `StatusEvent` (história stavov), večerná kontrola (`AttendanceCheck` + `AttendanceEntry`), prezenčka |
| `events` | kolektívky a akcie |
| `notifications` | upozornenia v aplikácii, e-mail, Web Push |
| `core` | oprávnenia, AuditLog, zborovňa, export PDF/Excel, PWA, obmedzenie pokusov |

## 4. Kľúčové pravidlá a ako sú zabezpečené

### 4.1 Stav žiaka = posledný StatusEvent
Žiak nemá stĺpec „aktuálny stav". Každá zmena (vrátnik, vychovávateľ, zborovňa, systém) vytvorí nový riadok `StatusEvent` s informáciou kto, kedy, odkiaľ a prečo. Aktuálny stav je stav z posledného riadku; žiak bez riadku je na internáte.
- Jediná funkcia, ktorá zapisuje stav: `attendance.services.change_status()`.
- Admin rozhranie má históriu len na čítanie.
- Prezenčka načíta stav všetkých žiakov **jedným SQL dotazom** (`Subquery` na posledný event).

Stavy `late` (meškanie) a `mismatch` (nezhoda) zapisuje funkcia `detect_alerts()` pri otvorení prezenčky. Je idempotentná – pri opakovanom spustení nič nezdvojí.

### 4.2 Oprávnenia a suplovanie
Vychovávateľ smie konať za skupinu, ak je jej vlastným vychovávateľom alebo má **platný `Coverage`** (od ≤ teraz < do) a sám nie je neprítomný. Ostatné skupiny vidí len na čítanie. Pretože sa oprávnenie počíta z času, prístup zástupu **zanikne sám** po skončení obdobia.

Automatické pridelenie zástupu (`accounts.services.pick_substitute`):
1. prvý dostupný z preferovaných zástupov v poradí,
2. inak vychovávateľ s najmenším počtom suplovaní v danom období,
3. pri zhode abecedne.
Neprítomný vychovávateľ nikdy nesupluje (žiadne reťazenie).

### 4.3 Večerná kontrola ako snapshot
Pri odoslaní sa uloží `AttendanceCheck` a pre každého žiaka `AttendanceEntry` so **skopírovaným** menom, výsledkom, časom „do kedy" a dôvodom. Neskoršie zmeny priepustiek alebo mien snapshot nezmenia. Databázové obmedzenie dovolí jednu kontrolu na skupinu a deň.

### 4.4 Zborovňa a audit
Spoločný účet; vychovávateľ si vyberie meno (voliteľný PIN uložený ako hash). Výber je v session, middleware ho po 5 minútach nečinnosti zruší. Každá zmena zo zborovne ide cez `core/staffroom.py`, ktorý zapíše `StatusEvent` (s `acting_educator`) aj `AuditLog`.

### 4.5 Nič sa neblokuje
Priepustka mimo okien 16:00–18:00 a po 20:00 sa uloží s upozornením. Odchod pred začiatkom priepustky sa zaznamená s varovaním „Ešte neplatí". Odchod bez priepustky sa zaznamená s poznámkou.

## 5. Hlavný tok

```mermaid
sequenceDiagram
    actor Ž as Žiak
    actor V as Vychovávateľ
    actor R as Vrátnik
    participant S as Server
    Ž->>S: nová priepustka (16:00–17:30, Obchod)
    S-->>V: upozornenie (aplikácia, e-mail, push)
    V->>S: Schváliť (HTMX)
    S-->>Ž: upozornenie „Priepustka schválená"
    R->>S: Odišiel
    S->>S: StatusEvent on_pass (+ varovanie „Ešte neplatí")
    R->>S: Prišiel
    S->>S: StatusEvent in_dorm
```

## 6. Bezpečnosť

- Prihlásenie Djanga, heslá ako hash (PBKDF2), obmedzenie pokusov (5 chýb → 15 min).
- Oprávnenia overuje server pri každej akcii (nie len skrytie tlačidla); otestované priamymi POST požiadavkami.
- CSRF ochrana na všetkých formulároch aj HTMX požiadavkách, autoescape v šablónach, `X-Frame-Options: DENY`.
- Tajomstvá (heslo DB, `SECRET_KEY`, VAPID) len v `.env`, ktorý nie je v gite.
- Pri `DEBUG=False` bezpečné cookies, presmerovanie na HTTPS, HSTS.

## 7. Technológie

| Technológia | Prečo |
|---|---|
| Django 5.2 LTS | hotové prihlásenie, admin, ORM, ochrana pred CSRF/XSS; dlhá podpora |
| PostgreSQL 16 | spoľahlivé transakcie a integritné obmedzenia |
| HTMX 2 | interaktivita bez React/Vue; logika ostáva na serveri |
| vlastné CSS | jednoduché, mobil first, akcent `#1f4e8c`, tlačidlá min. 44 px |
| reportlab, openpyxl | PDF a Excel čisto v Pythone (funguje na Windows) |
| pywebpush | Web Push podľa štandardu VAPID |
| pytest, ruff, pyright | testy, štýl kódu, kontrola typov |
