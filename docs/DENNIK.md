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

## Fáza 3 – suplovanie, kolektívky, notifikácie, PWA, bezpečnosť (2026-11-12)

**Čo pribudlo:** manuálny zástup z ľubovoľnej skupiny, preferovaní zástupovia (poradie), neprítomnosť (zadá vychovávateľ sám alebo zborovňa) s automatickým pridelením, zmena pridelenia v zborovni, kolektívky a akcie, upozornenia v aplikácii + e-mail + Web Push, PWA (manifest, ikony, service worker, offline stránka), obmedzenie pokusov o heslo/PIN. 148 testov.

**Suplovanie – rozhodnutia:**
- **Algoritmus `pick_substitute()`:** (1) prvý dostupný z preferovaných v poradí, (2) inak vychovávateľ s najmenším počtom suplovaní prekrývajúcich obdobie, (3) pri zhode abecedne podľa priezviska. „Dostupný" = nemá v tom období neprítomnosť.
- **Rovnomernosť pri viacerých skupinách:** keď chýba vychovávateľ s dvoma skupinami, každé pridelenie sa hneď uloží, takže pri druhej skupine už má prvý zástup vyššiu záťaž a vyberie sa iný (otestované).
- **Žiadne reťazenie:** neprítomný nie je nikdy vybraný ako zástup, a ak už nejaké suplovanie má, `managed_groups()` mu ho počas neprítomnosti nepočíta. Skupiny, ktoré neprítomný suploval, sa automaticky nepreraďujú – zborovňa ich preradí ručne (vidí ich v prehľade Suplovanie). Je to zámerne jednoduché; automatické preradenie by bolo ďalšie pravidlo navyše.
- **Existujúci zástup sa rešpektuje** – ak si vychovávateľ zástup vybral ručne, auto-pridelenie ho neprepíše.
- **Prístup zástupu zaniká sám** – oprávnenie sa vždy počíta z `valid_from/valid_to`, nič sa nemusí mazať.

**Notifikácie – rozhodnutia:**
- **Odosielajú sa až po uložení do DB** (`transaction.on_commit`) – ak by sa uloženie nepodarilo, nikto nedostane falošné upozornenie.
- **Tri kanály v jednej funkcii `notify()`**: záznam v aplikácii (stránka Upozornenia s počtom nových), e-mail (v dev do konzoly), Web Push (`pywebpush`). Chyba e-mailu ani pushu nezablokuje akciu používateľa; odber, ktorý prehliadač zrušil (HTTP 404/410), sa zmaže.
- **VAPID kľúče** generuje príkaz `python manage.py generate_vapid` a zapíše ich priamo do `.env` – súkromný kľúč sa nikdy nevypíše na obrazovku.

**PWA – rozhodnutia:**
- **Service worker na `/sw.js`** (nie v `/static/`), aby mal rozsah celej aplikácie.
- **Stránky s údajmi sa nekešujú** – len statika a offline stránka. Offline stránka je samostatná šablóna bez mena a CSRF tokenu, lebo sa ukladá do cache.
- **Ikony** kreslí skript `scripts/make_icons.py` (Pillow, už je nainštalovaný ako závislosť reportlabu): lístok priepustky na modrom pozadí.
- Overené v Chromiu: service worker `activated`, bez siete sa zobrazí offline stránka, v konzole žiadne chyby.

**Bezpečnostná kontrola (3.5):** plugin security-guidance sa v tejto relácii nenačítal (aktivuje sa až pri spustení v projekte), kontrola bola ručná + `manage.py check --deploy`.
- Prejdené: oprávnenia všetkých views (každá akcia nad žiakom/priepustkou/skupinou volá `permissions.py`), CSRF na všetkých POST (aj HTMX a push cez hlavičku), XSS (autoescape, žiadne `|safe`), presmerovanie po prihlásení (Django overuje `next`), tajomstvá len v `.env`, `X-Frame-Options: DENY`, bezpečné cookies pri `DEBUG=False`.
- **Opravené:** (1) neobmedzené hádanie hesla a 4-miestneho PIN-u → po 5 chybách zámok na 15 minút (`core/throttle.py`, cache Djanga, bez knižnice); (2) nový riadok v názve akcie by zhodil odoslanie e-mailu (`BadHeaderError`) → predmet sa čistí; (3) odber push prijme len `https://` adresu.
- **Vedome neriešené (popísať v práci):** `SECURE_HSTS_PRELOAD` (vyžaduje registráciu domény), Content-Security-Policy (aplikácia má 2 malé inline skripty; CSP by bola ďalšia vrstva pri nasadení), cache pre throttle je v pamäti procesu – pri viacerých procesoch na serveri treba zdieľanú cache.

## Fáza 4 – dokončenie a finálny code review (2026-11-12)

**Čo pribudlo:** úplné README (inštalácia na Windows, spustenie, demo účty, testy), `docs/architektura.md` (podklad pre text práce s diagramami), `docs/pokrytie-testov.md` (169 testov, pokrytie 95 %; meria sa vývojovým nástrojom `coverage`, ktorý nie je súčasťou aplikácie).

**Code review** (nezávislý recenzent, zameranie na oprávnenia a pravidlo StatusEvent). Potvrdil: oprávnenia sú na jednom mieste, jediný zápis stavu je `change_status()`, snapshot kontroly je správne nemenný. Nálezy (každý má regresný test v `tests/test_review_fixes.py`):

| # | Závažnosť | Nález | Oprava |
|---|---|---|---|
| 1 | kritická | Účet zborovne mohol cez obrazovky vychovávateľa schvaľovať a meniť stavy **bez vybraného mena a bez AuditLog** (aj zamknutý). | Obrazovky vychovávateľa už zborovňa nepoužíva; koná len cez svoje obrazovky, kde je výber mena a AuditLog povinný. |
| 2 | dôležitá | Starý nespracovaný odchod domov bez dátumu návratu „prebil" platnú priepustku na vrátnici. | Odchod bez dátumu návratu platí len v deň odchodu (`open_home_departures`). |
| 3 | dôležitá | Žiak, ktorý sa už vrátil, bol vo večernej kontrole zamknutý ako „na priepustke". | Predvyplní sa len priepustka, na ktorej žiak je, alebo platná priepustka, ktorú vrátnica ešte nespracovala. Meškajúci majú v dôvode „mešká". |
| 4 | dôležitá | Čiastočné suplovanie (alebo zástup, ktorý sám chýba) zablokovalo automatické pridelenie. | Za pokrytú sa považuje skupina len so zástupom na celé obdobie, ktorý je dostupný. |
| 5 | dôležitá | Akcia zborovne nebola v jednej transakcii – pri chybe mohol ostať stav bez AuditLog. | `@transaction.atomic` na akciách zborovne. |
| 6 | menšia | Dvojklik / dva počítače na vrátnici zapísali duplicitné eventy. | Odišiel/Prišiel nič nezapíše, ak už stav zodpovedá. |
| 9 | menšia | Večerná priepustka nemohla trvať cez polnoc (21:00–00:30). | `pass_end()`: ak „do" ≤ „od" a „od" je po 20:00, koniec je na druhý deň. |
| 10 | menšia | Ktokoľvek mohol piatimi zlými heslami zamknúť spoločný účet (zborovňa, vrátnica). | Zámok podľa mena **a** adresy počítača. |
| 11 | menšia | Admin pri „doma" zapísal zdroj „vychovávateľ". | Zdroj podľa roly. |
| 14 | menšia | Preferovaný zástup, ktorý už nie je vychovávateľ, zhodil celé zadanie neprítomnosti. | Preferovaní sa filtrujú aj podľa roly. |

**Vedome ponechané (do práce ako známe obmedzenia):**
- #7 `detect_alerts` beží pri otvorení prezenčky; pri dvoch súbežných načítaniach môže vzniknúť duplicitný systémový event (neškodí – stav je rovnaký). Riešením by bol plánovač úloh alebo zámok v DB.
- #12 Push odber zostáva v zariadení aj po odhlásení, kým sa neprihlási niekto iný. Riešenie: pri odhlásení zrušiť odber v prehliadači.
- #13 Neprítomný vychovávateľ môže dál spravovať vlastnú skupinu (zadanie zakazuje len *suplovanie* počas neprítomnosti) – zámerné, napr. keď sa vráti skôr.
- Priepustky zadané zborovňou majú ako „schválil" účet Zborovňa; meno vychovávateľa je v AuditLog.

## Redizajn podľa wireframov a reálne logo (2026-11-12)

**Zdroj:** dodané wireframy (`Wireframy priepustkový systém SIPOP.html`, 11 obrazoviek). Vyrenderoval som ich v Chromiu a UI prerobil podľa nich.

**Logo:** reálne logo Školského internátu, Karpatská 9, Poprad, stiahnuté z www.sipop.sk (`static/img/sipop-logo.png`). Z neho vznikol znak (`sipop-znak.png`) a PWA ikony (`scripts/make_icons.py`). **Pred zverejnením aplikácie mimo školy treba mať súhlas internátu s použitím loga.**

**Dizajnové rozhodnutia:**
- **Farby z loga:** tmavomodrá `#24315F` na značku a nadpisy, červená `#E02736` len ako akcent (aktívna položka menu, počet upozornení). Tlačidlá ostali `#1f4e8c`, ako žiada zadanie. Stavy majú farbu aj textový štítok (nie len farbu), meškanie a nezhoda sú navyše čiarkované – čitateľné aj pre farboslepých.
- **Písmo Source Sans 3** namiesto Atkinson Hyperlegible: Atkinson má preškrtnutú nulu, ktorá v číslach izieb (1Ø1) pôsobila ako chyba. Source Sans má tabuľkové číslice a dobrú diakritiku.
- **Tri rozloženia** (`templates/layouts/`): žiak (mobil: horná lišta + spodná navigácia Domov/Priepustky/Akcie/Profil), vychovávateľ (desktop bočné menu, mobil spodná navigácia Prehľad/Večerná kontrola/Viac), pracovisko (vrátnica, zborovňa: horná lišta s dátumom a časom).
- **Tabuľky sa na mobile menia na karty** čisto cez CSS (`stack-mobile`) – jedna šablóna pre mobil aj desktop, HTMX riadky (`#req-…`, `#row-…`) majú jedno ID.
- **Večerná kontrola:** jeden prepínač Prítomný/Chýba pre mobil aj desktop (wireframe mal na desktope rádiá v stĺpcoch – prepínač je väčší cieľ a netreba dvakrát ten istý formulár). Počty Prítomní/Chýba sa menia živo malým skriptom, chýbajúci riadok sa zvýrazní.
- **Zborovňa:** výber mena ostal na samostatnej obrazovke (bezpečnejšie s auto-zamknutím, overené testami), na ostatných stránkach je lišta „Zapisuje vychovávateľ: …". Zmena stavu žiaka je priamo na súhrne ako vo wireframe; deň a „od" sa doplnia na teraz.

**Nové funkcie, ktoré wireframy vyžadovali (s testami v `tests/test_wireframe_features.py`):** čas odchodu a návratu pri odchode domov (migrácia `passes 0002`), zrušenie suplovania (prebiehajúce skončí, plánované sa zmaže, AuditLog), stránka Priepustky pre vychovávateľa, vytvorenie priepustky s výberom žiaka, profil žiaka, zmena stavu priamo zo súhrnu zborovne, panel „Nová priepustka" vo vrátnici. `seed_demo` pridáva kolektívky a pár stavov, aby obrazovky neboli prázdne.

## Nový vlastný dizajn „Tatry večer“ (2026-11-12)

Používateľ predchádzajúci vzhľad podľa wireframov zamietol („UI je hrozné, ignoruj wireframy“). Dizajn je teraz vlastný; funkcie a testy ostali rovnaké.

- **Nápad:** internát je v Poprade pod Tatrami a znak internátu je strecha v tvare hrebeňa hôr. Domov žiaka a prihlásenie majú tmavomodrú „večernú“ plochu so siluetou Tatier (`partials/_mountains.html`, inline SVG). Je to jediný dekoratívny prvok, ostatné rozhranie je tiché.
- **Plochy bez rámčekov:** karty s jemným tieňom a väčším zaoblením namiesto orámovaných boxov a tabuliek všade.
- **Ikony:** vlastná SVG sada (`partials/_icons.html`, kreslené v štýle Lucide – ISC licencia), tag `{% icon "home" %}`. Navigácia je s ikonami – pôsobí ako aplikácia.
- **Žiak:** plávajúca tmavá spodná lišta, veľká karta „Tvoj stav“ s časom zmeny, dve akčné dlaždice, priepustky ako lístky s perforáciou, akcie s dátumovým štítkom.
- **Vychovávateľ:** tmavé bočné menu s ikonami a počtom upozornení, žiadosti ako karty (zelené Schváliť / červené Zamietnuť), žiaci s farebnými iniciálami (`|tone` – stále rovnaká farba pre žiaka), večerná kontrola s priebehom „X z Y označených“ a segmentovým prepínačom.
- **Vrátnica a zborovňa:** tmavá horná lišta s hodinami, kartičky s ikonami, filtre ako záložky, upozornenia ako farebné karty.
- **Písmo Figtree** (priateľské, čitateľné, s plnou slovenskou diakritikou).
- Farby ostávajú z loga (`#24315F`, akcent `#E02736`), tlačidlá `#1f4e8c` podľa zadania.

## Kontrola funkčnosti a responzivity (2026-11-13)

Automatický audit (Playwright): každá stránka každej roly v šírkach 360 / 390 / 768 / 1024 / 1366 px, raz s myšou a raz ako dotykové zariadenie. Kontroluje chyby v konzole, HTTP 4xx/5xx, vodorovné pretekanie a dotykové plochy pod 44 px. Hlavný tok overuje `scripts/walkthrough.py`.

- **Chyba – prázdne dátumové polia:** Django pri jazyku `sk` vypisoval do `<input type="date">` hodnotu `13.11.2026`, ktorú prehliadač zahodí. Predvyplnený dátum (nová priepustka, odchod domov, zborovňa) bol preto prázdny. Riešenie: `core/widgets.py` (vždy ISO formát), testy `tests/test_widgets.py`.
- **Chyba – starý dizajn z cache:** service worker mal napevno `sipop-v1`, po zmene CSS ostal v prehliadači starý súbor (obrovské ikony). Verzia cache je teraz hash obsahu súborov (`core/pwa.py`).
- **Tablet (48–64 rem):** riadky žiakov sa rozpadali. Rozloženie zoznamov a štatistík sa teraz riadi šírkou samotného zoznamu (CSS container queries), nie šírkou obrazovky – rovnako funguje s bočným menu aj bez neho. Vychovávateľ má na tablete širší obsah.
- **Dotyk:** na zariadeniach s prstom (`pointer: coarse`) majú všetky tlačidlá aspoň 44 px, na počítači ostávajú kompaktné.
- **Večerná kontrola na mobile:** tlačidlo „Odoslať kontrolu“ je prilepené nad spodnou lištou, netreba rolovať na koniec zoznamu.
- **Súhrn zborovne na mobile:** čísla ako mriežka políčok s popisom, riadok „Spolu“ má popisy, filter dňa a exporty sú zarovnané.
- **Upratanie:** ~45 inline štýlov v šablónach presunutých do pomenovaných CSS tried, odstránené nepoužité triedy.

## Kontrola kvality – funkcie, navigácia, dizajn, kód (2026-11-13)

**Postup:** najprv východiskový stav (ruff čistý, 184 testov zelených, preklik prešiel), potom kontrola po rolách. Na každú chybu vznikol najprv padajúci test (`tests/test_quality_pass.py`), až potom oprava. Na konci 286 testov.

**Nový nástroj `scripts/audit_screens.py`:** otvorí každú stránku každej roly (žiak, vychovávateľ s vlastnou skupinou aj bez nej, vrátnik, zborovňa, admin, neprihlásený) v šírkach 360/390/768/1024/1366 px, raz s myšou a raz ako dotykové zariadenie. Hlási chyby v konzole, odpovede HTTP ≥ 400, vodorovné pretekanie a ovládacie prvky menšie ako 44 px. Ukladá aj screenshoty, lebo automat nevidí všetko (napr. neštýlovanú stránku). Východiskový stav: 195 kombinácií stránka × šírka s nálezom (všetko malé dotykové plochy), po opravách 0.

**Nájdené chyby a opravy**

| Chyba | Prečo vznikla | Oprava |
|---|---|---|
| Zrušenie už skončeného suplovania mu **predĺžilo platnosť až do „teraz“** (zástup by spätne získal prístup). | `cancel_coverage` nastavoval koniec na aktuálny čas bez ohľadu na to, či suplovanie ešte beží. | Skončené suplovanie sa zrušiť nedá, používateľ dostane správu. |
| Akcia s dlhým názvom (nad cca 138 znakov) sa uložila, ale **odoslanie upozornenia spadlo** (chyba 500). | Nadpis upozornenia = „Kolektívka: “ + názov, stĺpec má 150 znakov. | `notify()` skracuje nadpis a text na dĺžku stĺpca. |
| Upravená požiadavka (`educator=abc` v zborovni, `?group=²`) skončila **chybou 500**. | ID sa bralo priamo z požiadavky; `"²".isdigit()` je v Pythone pravda, ale číslo to nie je. | `core/utils.int_or_none()` – čokoľvek iné než ID dá „nenašlo sa“ alebo predvolený výber. |
| Priepustka s rokom 9999 zhodila formulár. | Večerná priepustka cez polnoc pripočíta deň a dátum pretečie. | Formulár prijme roky 2020–2100 (ochrana pred preklepom; nie je to pravidlo okien, tie ďalej neblokujú). |
| Odchod domov s návratom v ten istý deň skôr než odchod prešiel. | Kontroloval sa len dátum. | Pri rovnakom dni sa porovná aj čas. |
| Vychovávateľ pri priepustke mimo okien **nedostal upozornenie** (žiak áno). | Varovanie bolo len vo view žiaka. | Rovnaké varovanie aj vychovávateľovi; priepustka sa uloží (nič sa neblokuje). |
| V zborovni v zozname priepustiek **chýbalo meno žiaka**. | Lístok priepustky bol navrhnutý pre žiaka, ktorý vidí len svoje. | Parameter `show_student` – meno a skupina. |
| Odoslanú večernú kontrolu vedel **admin upraviť alebo zmazať** v administrácii. | Model bol v admine zaregistrovaný bez obmedzení. | `ReadOnlyAdmin` – snapshot je len na čítanie, rovnako ako história stavov. |
| Offline stránka bola **bez štýlov**. | Používala triedy zo starého dizajnu, ktoré už v CSS nie sú. | Nové spoločné rozloženie `layouts/plain.html`. |
| Na vrátnici po Odišiel/Prišiel ostali **staré počty** v štatistikách a záložkách. | HTMX vymenil len riadok tabuľky. | Server pošle udalosť `gate-changed` (hlavička `HX-Trigger`) a stránka si jedným dotazom obnoví počty, záložky a panel upozornení. |
| Admin videl pri každej skupine „suplujem“. | Šablóna to odvodzovala zo spravovaných skupín a admin spravuje všetky. | Popis sa ukáže len vychovávateľovi. |

**Výkon zoznamov (N+1):** žiadosti na prehľade a stránka Priepustky robili dotaz na skupinu každého žiaka, súhrn zborovne dotaz na počet žiakov každej skupiny. Opravené cez `select_related` a `annotate(Count)`; testy `TestListQueries` strážia, že počet SQL dotazov nerastie s počtom riadkov.

**Navigácia – čo chýbalo**
- Vychovávateľ sa **na mobile nemal ako odhlásiť** (tlačidlo bolo len v bočnom menu na počítači). V zozname „Viac“ pribudli Upozornenia a Odhlásiť sa.
- Zborovňa po výbere mena nemala v lište upozornenia ani odhlásenie – pridané vedľa „Uzamknúť obrazovku“.
- Admin mal v menu odkaz „Suplovanie“, ktorý mu vrátil 403 (je to osobná obrazovka vychovávateľa). Admin ho už nevidí; namiesto toho má odkazy Vrátnica, Zborovňa, Administrácia a v administrácii Djanga odkazy späť do aplikácie (`templates/admin/base_site.html`).
- Chýbali stránky 403, 404, 500 a „formulár vypršal“ – pri `DEBUG=False` by používateľ videl holý anglický text. Všetky majú tlačidlo späť na úvod.
- Z Upozornení na pracovisku (vrátnik, zborovňa, admin) vedie „Späť na pracovisko“.
- Prázdne stavy hovoria, čo ďalej (odkaz na novú priepustku, kto pridáva žiakov, ako vznikne suplovanie).
- Test `tests/test_permission_matrix.py` prejde **každú adresu ako každá rola**: cudzia rola dostane 403, nikdy 500 ani údaje. Adresy berie priamo z `core/urls.py`, takže nová obrazovka sa otestuje sama.

**Dizajn (doladenie, nie prerábka)**
- **Dotykové plochy:** pravidlo pre 44 px bolo v CSS skôr než základné pravidlo `.tab`, ktoré ho prebilo (rovnaká špecifickosť – vyhráva neskoršie). Dotykový blok je teraz na konci súboru a platí aj pre prepínač Prítomný/Chýba, logo a odkazy v kartách.
- **Kontrast (WCAG AA 4,5:1):** prepočítané všetky dvojice farieb. Nevyhovel len drobný text vo farbe `--faint` (2,6:1) – „nepovinné“, čas zmeny stavu, počty v záložkách. Na text sa používa `--muted`; `--faint` ostal len pre ikony.
- **Focus:** obrys pri ovládaní klávesnicou bol svetlomodrý (2,2:1 na bielej). Teraz je vo farbe tlačidiel a na tmavých plochách biely. Pribudol odkaz „Preskočiť na obsah“ (prvé stlačenie Tab).
- `prefers-reduced-motion` vypína aj animácie a posun dlaždíc, nielen prechody.
- Jedna ikona pre kolektívky (kalendár) všade, vlastná ikona pre administráciu; posledný inline štýl (sprite ikon) je preč.
- Farba lišty v manifeste PWA je zjednotená so stránkou (`#24315f`).

**Vedome ponechané**
- `check --deploy` pri `DEBUG=False` hlási už len `SECURE_HSTS_PRELOAD` (vyžaduje registráciu domény) – bez zmeny.
- Inline `onchange` pri výbere skupiny a dva malé inline skripty: bez JavaScriptu funguje tlačidlo „Zobraziť“; presun do súboru má zmysel až s Content-Security-Policy.
- Písmo Figtree sa načíta z Google Fonts; bez internetu sa použije systémové písmo.
- Admin koná na obrazovkách vychovávateľa pod vlastným menom bez AuditLog – nie je to spoločný účet, autor je v `StatusEvent.created_by`.
- Známe obmedzenia z fázy 4 (#7, #12, #13) ostávajú.
- `pyright` nie je vo venv nainštalovaný, v tejto kontrole nebežal.
- Žiadna nová knižnica.

## Nasadenie na server vo VirtualBoxe (2026-11-14)

Aplikácia beží na samostatnej VM `sipop-server` (Debian 13, gunicorn + nginx + PostgreSQL) a verejne cez
Cloudflare Tunnel s HTTPS. Postup a architektúra sú v `docs/nasadenie.md`.

**Problémy pri nasadzovaní**

| Problém | Príčina | Riešenie |
|---|---|---|
| Prvá inštalácia Debianu nainštalovala celé GNOME. | Šablóna VirtualBoxu nechá predvolený výber balíkov. | `--package-selection-adjustment=minimal` a vlastná šablóna s `sudo`. |
| SSH kľúč sa nezapísal do nového systému. | Príkaz po inštalácii beží v prostredí inštalátora. | `chroot /target`, skript v base64 (PowerShell kazí úvodzovky). |
| Inštalátor zamrzol pri delení disku. | Izolácia jadra (VBS) → VirtualBox beží cez Hyper-V (NEM), s 2 CPU sa zasekáva. | VM má 1 CPU. |
| `deploy.ps1` nenašiel IP adresu VM. | `guestproperty get` vo VirtualBoxe 7.2 vracia „No value set!“. | IP sa číta z `guestproperty enumerate`. |
| sudo odmietalo heslo. | PowerShell 5.1 posiela do rúry BOM a CRLF. | Server ich pred sudo odstráni (`sed`). |

**Overené:** prihlasovacia stránka cez nginx (200), prihlásenie žiaka cez verejnú HTTPS adresu, service worker,
statické súbory, hlavičky HSTS a `X-Frame-Options`. `check --deploy` hlási len `SECURE_HSTS_PRELOAD`.

## Odstránenie „AI“ prvkov z rozhrania (2026-11-14)

Cieľ: aby aplikácia nepôsobila ako vygenerovaná. Dizajn ostal, nahradili sa len typické šablónové prvky
(návrh `docs/superpowers/specs/2026-11-14-de-ai-polish-design.md`).

- **Texty:** reklamné vety na prihlásení („Priepustky bez papiera.“, „schváli jedným ťuknutím“) a „hneď“
  v popisoch nahradené vecným školským jazykom.
- **Štítky stavu** ostali ako pilulky, bez bodky.
- **Krúžky s iniciálami** pri žiakoch zrušené (prehľad, žiadosti, večerná kontrola, vrátnica, zborovňa,
  profil). Ostávajú len pri vychovávateľoch. Riadok žiaka (`.person`) má mriežku bez stĺpca pre avatar.
- Vedome bez zmeny: ikony v tlačidlách, štatistické dlaždice, domov žiaka, hory, písmo, farby.
- Testy `tests/test_copy.py` strážia texty prihlásenia a že vrátnica ani prehľad nemajú krúžky žiakov.

## Zarovnanie a konzistencia ikon (2026-11-14)

Podľa zásad z dizajnových systémov (jedna hrúbka čiary pre celú sadu ikon, malá stupnica veľkostí,
ikona pri texte zarovnaná na stred, spoločné zarovnávacie línie):

- **Ikony:** čiara má na obrazovke vždy 1,75 px (`vector-effect: non-scaling-stroke`) – predtým boli
  28px ikony ťažšie a malé tenšie. Stupnica 16 / 20 / 24 / 28 px (zrušená osamotená 15px). Medzera ikona–text
  všade 0,5 rem.
- **Význam ikon:** „Na priepustke“ má ikonu priepustky (nie šípku „Odišiel“), Vrátnica v menu má ikonu dverí,
  „Vychovávateľ chýba“ ikonu osoby s krížikom (kalendár znamená v aplikácii akcie).
- **Lišty v línii s obsahom:** logo a tlačidlá hornej lišty (žiak, vychovávateľ na mobile, vrátnica,
  zborovňa) začínajú a končia tam, kde stĺpec obsahu (premenné `--col`, `--gutter`). Zvonček je
  zarovnaný opticky – presahuje len jeho dotyková plocha, nie samotná ikona.
- **Karty:** jedno vnútorné odsadenie 1 rem, takže ikony a texty kariet pod sebou ležia v jednej línii.
- **Vrátnica:** panel upozornení začína presne pod poslednou dlaždicou štatistík (spoločná 4-stĺpcová mriežka).

## Typické chyby webových aplikácií (2026-11-14)

Kontrola na bežiacom serveri (DEBUG=False, za nginx a Cloudflare tunelom). Stránky 403/404/500/CSRF už existovali.

| Problém | Príčina | Riešenie |
|---|---|---|
| Zámok po 5 zlých heslách reálne nefungoval. | Cache bola v pamäti každého procesu gunicornu zvlášť (3 procesy = 15 pokusov, reštart = nula). | Spoločná `DatabaseCache` (`createcachetable` v `setup.sh`). |
| Zámok „meno + IP“ zamkol spoločný účet (vrátnica) pre všetkých. | Za proxy je `REMOTE_ADDR` vždy 127.0.0.1. | `core/net.py` – skutočná IP z `CF-Connecting-IP`, len ak `BEHIND_PROXY` (inak by sa dala podvrhnúť). |
| Hláška pri zlom hesle bola Djangova úradná („Zadajte prosím… Všimnite si…“). | Predvolený text `AuthenticationForm`. | „Nesprávne meno alebo heslo.“ Rovnaký tón aj pri PIN-e zborovne. |
| Po vypršaní prihlásenia sa prihlasovacia stránka vložila do riadku tabuľky. | HTMX nasleduje presmerovanie a výsledok vymení za cieľ. | `HtmxLoginRedirectMiddleware` vráti `HX-Redirect` – presmeruje sa celá stránka. |
| Pri výpadku siete alebo chybe servera sa po kliknutí nestalo nič. | HTMX chyby nikto nespracoval. | Hláška „Zmena sa neuložila – …“ (`app.js`, `.net-error`). |
| Dvojklik odoslal formulár dvakrát. | — | Tlačidlá sa po odoslaní vypnú; po návrate Späť sa zapnú. |
| Zrušenie suplovania bez potvrdenia. | — | `data-confirm` na formulári. |
| `/favicon.ico` vracal 404. | Prehliadače ho žiadajú automaticky. | Presmerovanie na ikonu aplikácie. |

Overené na serveri: 6. pokus je zamknutý, favicon 301, HTMX bez prihlásenia dostane `HX-Redirect`,
hláška pri výpadku siete (Playwright, offline režim). Testy: `tests/test_hardening.py`.

### Content-Security-Policy a stránkovanie

- **CSP hlavička** (`ContentSecurityPolicyMiddleware`): prehliadač spustí len skripty z `/static/`,
  takže podstrčený `<script>` (napr. v mene alebo poznámke) by sa nevykonal. Predtým to nešlo,
  lebo v šablónach boli inline skripty a `onchange="…"` – presunuté do `app.js`
  (`data-autosubmit`, `data-idle-reload`, priebeh večernej kontroly). HTMX má vypnuté vlastné
  `<style>` a `eval` (`htmx-config`). Povolené je ešte písmo z Google Fonts.
- **Stránkovanie:** upozornenia a priepustky žiaka sa predtým ticho orezali na 50 – teraz po
  30 na stranu (`?strana=2`, tlačidlá Novšie / Staršie). Ostatné zoznamy sú obmedzené časom
  alebo počtom žiakov.
- Test `test_templates_have_no_inline_javascript` stráži, aby sa inline skript do šablón nevrátil.

## Upratanie kódu (2026-11-14)

- Komentáre a docstringy len tam, kde vysvetľujú *prečo* (nie čo robí funkcia s jasným menom), bez diakritiky.
  Texty v rozhraní ostali s diakritikou.
- Testy presunuté zo súborov pomenovaných podľa etáp práce (`test_review_fixes`, `test_quality_pass`,
  `test_wireframe_features`, `test_hardening`, `test_csp_paging`, `test_copy`) k funkciám, ktoré testujú
  (`test_gate`, `test_security`, `test_passes`…, nové `test_layout` a `test_queries`). Počet testov sa
  nezmenil (351). Spoločné `staffroom_client` je v `conftest.py`, `select_educator` vo `factories.py`.

