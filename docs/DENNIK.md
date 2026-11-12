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
