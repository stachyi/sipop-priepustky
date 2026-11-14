# Prehľad pokrytia testami

Stav k 12. 11. 2026: **178 testov, pokrytie 95 %** (bez migrácií).

Meranie (vývojový nástroj `coverage`, nie je súčasťou aplikácie):

```powershell
pip install coverage
python -m coverage run --source=accounts,passes,attendance,events,notifications,core --omit="*/migrations/*" -m pytest
python -m coverage report --skip-empty
```

## Čo testy pokrývajú

| Oblasť | Súbor testov | Príklady overených pravidiel |
|---|---|---|
| Stav žiaka | `test_models.py`, `test_gate.py` | stav = posledný StatusEvent; meškanie, nezhoda; „Ešte neplatí" neblokuje |
| Oprávnenia | `test_permissions.py`, `test_educator.py` | cudzia skupina = 403; zástup stratí prístup po konci obdobia |
| Priepustky | `test_passes.py` | „do" > „od"; okná 16–18 a po 20:00 len varujú |
| Večerná kontrola | `test_evening_check.py` | snapshot sa nezmení; 1 kontrola za deň |
| Zborovňa | `test_staffroom.py` | PIN, auto-zamknutie, AuditLog s menom vychovávateľa |
| Export | `test_exports.py` | čísla v Exceli, platné PDF |
| Suplovanie | `test_coverage.py` | preferované poradie, rovnomernosť, žiadne reťazenie |
| Notifikácie | `test_notifications.py` | správni príjemcovia, push, zrušené odbery |
| PWA, bezpečnosť | `test_pwa.py`, `test_security.py` | manifest, SW, offline; obmedzenie pokusov |
| Rozloženie, navigácia | `test_layout.py` | odhlásenie na mobile, menu admina, žiadne krúžky žiakov |
| Výkon zoznamov | `test_queries.py` | počet SQL dotazov nerastie s počtom riadkov (N+1) |
| Ľubovoľná adresa × rola | `test_permission_matrix.py` | cudzia rola 403, nezmyselný vstup nikdy 500 |

## Výstup merania

```text
Name                                                  Stmts   Miss  Cover
-------------------------------------------------------------------------
accounts\admin.py                                        31      0   100%
accounts\apps.py                                          4      0   100%
accounts\auth.py                                         21      0   100%
accounts\forms.py                                        54      1    98%
accounts\models.py                                      121      6    95%
accounts\services.py                                     76      6    92%
accounts\views.py                                        54      9    83%
attendance\admin.py                                      25      1    96%
attendance\apps.py                                        4      0   100%
attendance\models.py                                     61      3    95%
attendance\services.py                                  148      4    97%
attendance\views.py                                     126     17    87%
core\admin.py                                            12      0   100%
core\apps.py                                              4      0   100%
core\audit.py                                             4      0   100%
core\context_processors.py                               10      0   100%
core\exports.py                                          79      1    99%
core\forms.py                                            31      1    97%
core\management\commands\seed_demo.py                    46      0   100%
core\models.py                                           16      0   100%
core\permissions.py                                      40      2    95%
core\pwa.py                                              14      0   100%
core\staffroom.py                                        62      0   100%
core\templatetags\sipop.py                               12      2    83%
core\throttle.py                                         16      2    88%
core\urls.py                                             10      0   100%
core\views.py                                           114      8    93%
events\admin.py                                           7      0   100%
events\apps.py                                            4      0   100%
events\models.py                                         21      1    95%
events\services.py                                       23      1    96%
events\views.py                                          30      2    93%
notifications\admin.py                                    8      0   100%
notifications\apps.py                                     4      0   100%
notifications\management\commands\generate_vapid.py      30      0   100%
notifications\models.py                                  26      2    92%
notifications\services.py                                30      1    97%
notifications\triggers.py                                33      1    97%
notifications\views.py                                   26      1    96%
passes\admin.py                                          12      0   100%
passes\apps.py                                            4      0   100%
passes\forms.py                                          43      1    98%
passes\models.py                                         55      3    95%
passes\services.py                                       59      1    98%
passes\views.py                                         109      8    93%
-------------------------------------------------------------------------
TOTAL                                                  1719     85    95%

11 empty files skipped.
```
