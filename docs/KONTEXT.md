# KONTEXT – zadanie projektu SIPOP Priepustky

> Doslovná kópia sekcie ZADANIE z pôvodného promptu. Zdroj pravdy pre požiadavky.

PROJEKT
Webová aplikácia nahrádzajúca papierové priepustky na internáte SIPOP (maturitná práca 2026/27). Cieľ: eliminovať fyzické priepustky, digitalizovať a zjednodušiť systém priepustiek a prítomnosti. Metodika: priepustky sú jednoduchý systém prítomnosti a nahlasovania. Mimo rozsahu: čítačka kariet, SMS, eskalácie.

ROLE
student, educator, gatekeeper, staffroom (spoločný účet zborovne), admin.

ŽIAK (mobil)
- Domov so stavom, nová priepustka (dátum, od–do, kam/čo, poznámka), nahlásenie odchodu domov (iba nahlási, ide na vrátnicu bez schvaľovania), zoznam mojich priepustiek so stavom (čaká, schválená, zamietnutá + dôvod), kolektívky a akcie.
- Upozornenia: e-mail + push. Nie SMS.

VYCHOVÁVATEĽ (mobil aj desktop)
- Vidí všetkých žiakov (len na čítanie) rozdelených do výchovných skupín. Meniť stav, schvaľovať a vytvárať priepustky môže iba za SVOJU skupinu a za skupiny, ktoré aktuálne supluje (pozri sekciu SUPLOVANIE). Zborovňa môže meniť stav ľubovoľného žiaka (so záznamom).
- Dostane upozornenie na novú žiadosť. Schváli (nemusí) alebo zamietne, dôvod nepovinný. Po schválení ide priepustka hneď na vrátnicu.
- Môže vytvoriť priepustku žiakovi a nastaviť stav „doma".
- Prehľad prítomnosti: kto je na internáte / na priepustke / doma.
- Večerná kontrola 20:00 za svoju skupinu.
- Kolektívky a akcie: typ, názov, dátum, čas, miesto, skupiny; žiaci dostanú upozornenie.

SUPLOVANIE (vychovávatelia z cudzích skupín)
- Vychovávateľ si môže ZVOLIŤ zástup spomedzi všetkých vychovávateľov (aj z iných skupín) na obdobie od–do (Coverage, source=manual). Môže si nastaviť aj poradie preferovaných zástupov (PreferredSubstitute).
- AUTOMATICKÉ pridelenie: keď vychovávateľ chýba (Absence zadá on sám, zborovňa alebo admin) a pre jeho skupinu nie je zástup, systém pridelí zástup (Coverage, source=auto): najprv prvý dostupný z jeho preferovaných, inak vychovávateľ s najmenším počtom aktuálne suplovaných skupín (pri zhode abecedne). Nikto nesuplje, kým je sám neprítomný, žiadne reťazenie. Zástup aj chýbajúci dostanú upozornenie. Zborovňa/admin môže pridelenie zmeniť. Všetko do AuditLog.
- Zástup dočasne vidí detaily a žiadosti skupiny a môže konať (schvaľovať, vytvárať priepustky, robiť večernú kontrolu). Po skončení obdobia prístup zanikne. Mechanizmus: model Permission/Coverage s valid_from/valid_to, jeden spoločný pre suplovanie aj dočasné poverenia.

VRÁTNIK (desktop)
- Prezenčka: kto je a nie je na internáte, filter podľa stavu, hľadanie.
- Tlačidlá Odišiel / Prišiel. Priepustka sa zobrazí hneď po schválení; ak žiak odchádza pred začiatkom platnosti, zobrazí sa varovanie „Ešte neplatí" (nič sa neblokuje).
- Panel upozornení: nezhody (je na priepustke, ale evidovaný na internáte) a meškania (priepustka vypršala).

ZBOROVŇA (desktop, spoločný účet)
- Jeden spoločný účet (počítač v zborovni). Vychovávateľ si vyberie svoje meno (voliteľný PIN, automatické zamknutie po nečinnosti, tlačidlo Uzamknúť). Každá zmena sa zapíše do AuditLog s menom vybraného vychovávateľa a časom.
- Súhrn večernej kontroly po skupinách: odovzdaná (áno/čaká + čas), celkom, prítomní, doma, na priepustke, chýba, riadok spolu.
- Zoznam priepustiek s časom „do kedy" a dôvodom (údaje, ktoré sa diktujú zodpovednému vychovávateľovi).
- Export dňa do PDF a Excelu (nahrádza papierovú knihu; papierová archivácia nie je).
- Zmena stavu žiaka (priepustka s časom a dôvodom, alebo „doma").
- Zborovňa môže zadať, že vychovávateľ chýba (spustí automatické pridelenie zástupu).

VEČERNÁ KONTROLA (20:00)
- Robí ju vychovávateľ skupiny (alebo zástup). Žiaci doma a na priepustke sú predvyplnení z priepustiek (priepustka musí mať „do kedy" a dôvod); ostatných označí Prítomný / Chýba.
- Pri odoslaní sa uloží snapshot (AttendanceCheck + AttendanceEntry); neskoršie zmeny priepustiek ho nemenia. Údaje sa zobrazia v zborovni. Hľadanie žiaka, ktorý chýba bez priepustky, sa rieši mimo systému.
- Bonus (fáza 4): dočasné poverenie žiaka robiť kontrolu cez Permission.

STAVY ŽIAKA
in_dorm (na internáte), on_pass (na priepustke), home (doma), late (meškanie), mismatch (nezhoda).
Každá zmena stavu = nový záznam StatusEvent (kto, kedy, odkiaľ, prečo). Aktuálny stav sa číta z posledného eventu. Nikdy neprepisuj stav bez eventu.
Priepustka: pending → approved / rejected. Priepustky sú potrebné 16:00–18:00 a po 20:00; mimo týchto okien systém iba upozorní, nikdy neblokuje.

TABUĽKY (návrh, uprav podľa potreby a zdôvodni)
users, students, groups, rooms, passes, home_departures, status_events, permissions/coverages, absences, preferred_substitutes, attendance_checks, attendance_entries, events, notifications, push_subscriptions, audit_log.

OBRAZOVKY (podľa wireframov nižšie)
Žiak mobil: domov, nová priepustka, odchod domov.
Vychovávateľ desktop: prehľad skupiny (výber skupiny, banner suplovania, počty, žiadosti na schválenie, zoznam žiakov), večerná kontrola, suplovanie a kolektívky.
Vychovávateľ mobil: prehľad, večerná kontrola, viac (suplovanie + kolektívky), spodná navigácia.
Vrátnik: prezenčka. Zborovňa: súhrn.
Pridaj obrazovky, ktoré wireframy nemajú: prihlásenie, výber zástupu z cudzích skupín + preferovaní zástupovia, zadanie neprítomnosti vychovávateľa.

## Poznámka k wireframom

Wireframy neboli dodané (placeholder v prompte ostal prázdny). UI je navrhnuté podľa textového popisu obrazoviek vyššie; po dodaní wireframov sa upraví.
