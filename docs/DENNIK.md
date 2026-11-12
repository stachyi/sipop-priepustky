# Denník rozhodnutí – SIPOP Priepustky

Sem sa zapisuje, čo sa urobilo, prečo a aké boli alternatívy. Slúži ako podklad k obhajobe.

## Fáza 0 – prostredie a návrh (2026-11-12)

### Prostredie
- **PostgreSQL 16** nainštalovaný cez `winget` (tichá inštalácia, služba `postgresql-x64-16`).
- **Heslá** (superuser `postgres` aj `sipop_app`) boli vygenerované náhodne a sú **len v `.env`** (v `.gitignore`). Nikde v chate ani v gite.
- **Rola `sipop_app`**: `NOSUPERUSER NOCREATEROLE`, ale **`CREATEDB`** – pytest-django si pri testoch vytvára dočasnú databázu `test_sipop`. Alternatíva (testy na SQLite) by testovala inú databázu, než beží v produkcii. Rola je vlastníkom DB `sipop`, aby mohla robiť migrácie (od PostgreSQL 15 nemá PUBLIC právo CREATE v schéme `public`).
- **venv mimo OneDrive** (`%LOCALAPPDATA%\sipop-venv`): OneDrive synchronizuje tisíce malých súborov a zamyká ich; cesta k projektu má diakritiku (`Počítač`). Zatiaľ s diakritikou žiadny problém nenastal.
- **Django 5.2 LTS** (nie 6.x): zadanie chce 5.x a LTS má podporu do 2028.

### Pluginy a skills
- Pluginy sú nainštalované so `--scope project` (zapísané v `.claude/settings.json`), aktivujú sa pri spustení Claude Code v priečinku projektu.
- Z repozitára kjnez/claude-code-django (MIT) skopírovaných 5 skills; licencia priložená v `.claude/skills/LICENSE-claude-code-django.txt`. Skills odporúčajú Factory Boy – **nepoužívame** (nie je v zozname knižníc); testovacie dáta robia jednoduché funkcie v `tests/factories.py`.

### Návrh (brainstorming v autonómnom režime)
- **Wireframy neboli dodané** – UI je podľa textového popisu obrazoviek, po dodaní sa upraví.
- **Stav žiaka = posledný `StatusEvent`.** Žiadne pole „aktuálny stav" na žiakovi, ktoré by sa mohlo rozísť s históriou. Ak žiak nemá žiadny event, je `in_dorm`.
- **`late` a `mismatch` sú tiež eventy** (`source=system`). Vytvára ich `detect_alerts()`, ktorá sa spustí pri načítaní prezenčky vrátnika (bez cronu – jednoduchšie). Je idempotentná: event zapíše len vtedy, ak sa stav naozaj mení.
  - `late`: žiak je na priepustke a jej „do" už uplynulo.
  - `mismatch`: žiak má schválenú priepustku, ktorej platnosť už začala, ale je evidovaný na internáte.
- **Jeden model `Coverage`** pre suplovanie (manuálne aj automatické) aj budúce poverenia – zadanie to tak chce; oprávnenie sa vždy pýta „má používateľ platný Coverage pre túto skupinu v čase X?".
- **Biznis logika v `services.py`, oprávnenia v `core/permissions.py`** – views sú tenké, testuje sa hlavne logika.
- **Jazyk:** aplikácia je jednojazyčná. Texty UI sú priamo po slovensky, `LANGUAGE_CODE="sk"` dáva slovenské preklady vstavaných textov Djanga (gettext). Obaľovať každý text do `gettext` by bolo zbytočné, keď druhý jazyk nie je v rozsahu.
- **HTMX** je stiahnutý ako statický súbor (`static/js/htmx.min.js`), nie cez CDN – funguje aj offline a v PWA.
- **Odchod domov** (`HomeDeparture`) sa neschvaľuje; vrátnik ho vidí v zozname a tlačidlom Odišiel nastaví stav `home`. Vychovávateľ/zborovňa môže stav `home` nastaviť priamo.

### Kostra (kroky 0.4–0.6)
- **Čo pribudlo:** 6 aplikácií, všetky modely z `docs/datovy-model.md`, admin, `seed_demo`, 26 testov.
- **Kroky 0.4 a 0.5 spojené:** `StatusEvent` odkazuje na `Pass` a `HomeDeparture`, takže migrácie dávalo zmysel vytvoriť naraz.
- **Integritné pravidlá v databáze:** `CheckConstraint` „do > od" (priepustka, suplovanie, neprítomnosť), `UniqueConstraint` jedna večerná kontrola na skupinu a deň. Chyba v kóde tak nemôže uložiť nezmysel.
- **História je v admine len na čítanie** (`StatusEvent`, `AuditLog`) – ani admin ich nemôže prepísať, čo chráni pravidlo „stav len cez event".
- **`seed_demo`** odmietne bežať pri `DEBUG=False` (bez `--force`), aby sa demo heslá nedostali na ostrý server.
- **Nová knižnica `django-stubs`** (len vývoj): bez nej pyright hlásil 16 falošných chýb (nerozumie poliam modelov). Nie je potrebná za behu aplikácie. Alternatíva – vypnúť kontroly v pyright – by znížila jeho užitočnosť.
- **Konzola Windows** (pozn.: platí aj pre skripty) zobrazuje diakritiku z `manage.py` zle (kódová stránka); dáta v DB sú v poriadku. Riešenie: `$env:PYTHONUTF8=1` (v README).

## Fáza 1 – jadro (2026-11-12)

**Čo pribudlo:** prihlásenie a presmerovanie podľa roly, `core/permissions.py`, obrazovky žiaka (domov, nová priepustka, odchod domov, moje priepustky), prehľad vychovávateľa (výber skupiny, banner suplovania, počty, žiadosti, žiaci), schválenie/zamietnutie cez HTMX, vytvorenie priepustky a „doma", prezenčka vrátnika s Odišiel/Prišiel, „Ešte neplatí", panel nezhôd a meškaní. 83 testov.

**Rozhodnutia a prečo:**
- **URL podľa rolí v jednom súbore** (`core/urls.py`, menné priestory `student`, `educator`, `gate`, `staffroom`). Pri obhajobe sa dá na jednom mieste ukázať, kto má aké obrazovky. Alternatíva (urls v každej app) by rozhádzala obrazovky jednej roly do viacerých súborov.
- **Kontrola oprávnení vo views cez funkcie z `permissions.py`**, nie v šablónach. Šablóna len skryje tlačidlo; server aj tak vráti 403 pri priamom POST (otestované).
- **Aktuálny stav všetkých žiakov jedným SQL dotazom** (`students_with_status()` so `Subquery`) – prezenčka nespraví 1 dotaz na každého žiaka.
- **Odchod bez priepustky sa zaznamená** ako `on_pass` s dôvodom „Bez priepustky" – mimo okien priepustka nie je potrebná a systém nikdy neblokuje.
- **„Prišiel" sa naviaže na priepustku** posledného eventu. Vďaka tomu `detect_alerts()` vie, že priepustku už spracoval človek, a neoznačí žiaka znova ako nezhodu.
- **Nezhoda sa sama zruší**, keď priepustka vyprší nevyužitá (žiak nikam nešiel) – inak by svietila donekonečna.
- **Progresívne vylepšenie:** všetky HTMX tlačidlá sú zároveň obyčajné formuláre (`formaction`), takže fungujú aj bez JavaScriptu.
- **Písmo Atkinson Hyperlegible** (navrhnuté pre čitateľnosť, rozlišuje 0/O preškrtnutou nulou). Ak nie je internet, použije sa systémové písmo.
- **Preklik cez Playwright**: plugin playwright sa aktivuje až v relácii spustenej priamo v projekte, preto preklik robí skript `scripts/walkthrough.py` s Python balíkom `playwright` (len vývojový nástroj, nie je v `requirements.txt` aplikácie; inštalácia: `pip install playwright` + `python -m playwright install chromium`). Výhoda: preklik sa dá kedykoľvek zopakovať. Screenshoty v `docs/screens/`.
- **Nájdené pri preklikaní a opravené:** zdvojené „Ešte neplatí" vo vrátnici, stiesnené riadky žiakov na mobile.

## Fáza 2 – večerná kontrola, zborovňa, export (2026-11-12)

**Čo pribudlo:** večerná kontrola so snapshotom, zborovňa (výber mena + PIN, auto-zamknutie, Uzamknúť, súhrn po skupinách, priepustky dňa, zmena stavu žiaka s AuditLog), export dňa do PDF a Excelu. 109 testov.

**Rozhodnutia a prečo:**
- **Snapshot kopíruje údaje** (meno, „do kedy", dôvod) do `AttendanceEntry`, nie len odkaz na priepustku. Neskoršia zmena priepustky alebo mena žiaka tak snapshot nezmení (otestované).
- **Jedna kontrola na skupinu a deň** stráži `UniqueConstraint` v DB aj kontrola v službe; súbežné odoslanie z dvoch mobilov skončí zrozumiteľnou chybou, nie duplicitou.
- **Predvyplnení žiaci sú zamknutí** (doma / na priepustke s „do kedy" a dôvodom); vychovávateľ označuje len ostatných Prítomný/Chýba, ako hovorí zadanie. Kontrolu robí vychovávateľ alebo zástup (nie účet zborovne).
- **Zborovňa – výber mena v session** (`staffroom_educator_id`) a **auto-zamknutie v middleware** (`StaffroomLockMiddleware`, 5 minút, nastaviteľné `STAFFROOM_LOCK_MINUTES`). Na strane prehliadača malý skript po nečinnosti obnoví stránku, aby na obrazovke nezostali údaje. Alternatíva – samostatné prihlásenie každého vychovávateľa – by bola pomalá na spoločnom počítači.
- **PIN je uložený ako hash** (rovnaký mechanizmus ako heslá Djanga), nikdy ako text.
- **Každá akcia zborovne ide cez `core/staffroom.py`**, ktorý zapíše `StatusEvent` (so `acting_educator`) aj `AuditLog`. Nedá sa zabudnúť na audit.
- **Zborovňa pri priepustke vyžaduje „do kedy" aj dôvod** – sú to údaje, ktoré sa diktujú zodpovednému vychovávateľovi.
- **Export:** jedna funkcia `day_report()` pripraví riadky a Excel aj PDF z nej len kreslia – čísla sú v oboch vždy rovnaké. PDF používa TTF písmo Arial z Windows (`PDF_FONT_PATH`), lebo štandardné PDF písma nemajú znaky ako č, ľ, ť; ak písmo chýba, použije sa Helvetica bez diakritiky.
- **Súhrn berie čísla zo snapshotov**, nie zo živých stavov – zborovňa vidí presne to, čo vychovávateľ odoslal.
