---
status: accepted
---

# ADR 0009: Shell - shellcheck z PyPI przez uvx jako R8, R3/R4 shella jawnie niemierzone

Status: accepted (Piotrek, T-268 krok 4: shellcheck jako paczka `shellcheck-py` uruchamiana przez `uvx` z przypiętą
wersją, checker stdlib-only, `.shellcheckrc` rozdawany przez `standard sync` i pilnowany jako dryf R8, wpis w
`catalog.toml [ci.tools]`, dług w baseline bez zapadki na liczbę plików; R3/R4 shella uczciwie niemierzone);
implementacja CORI 2026-12-15.
Data: 2026-12-15.

## Kontekst

Po ADR 0006 shell (`.sh`, `.bash`) ma tylko R2 i jeden wpis `UNMEASURED shell` na repo. Skrypty bez rozszerzenia z
shebangiem (`bin/masz`, `gradlew`, 11 plików w InfraAutomation) nie miały nawet R2. Typowe błędy skryptów
(niecytowane zmienne, `cd` bez `|| exit`, `$(...)` dzielone na słowa) nie były niczym łapane.

Ryzyko, przed którym chroni: skrypt shella, który psuje się na nazwie ze spacją, nieudanym `cd` albo pustej
zmiennej, a standard jest zielony. Mierzone przez: liczbę uwag shellcheck per (plik, kod SC) jako R8, z zapadką.

## Decyzja

1. **Checker uruchamia shellcheck sam przez `uvx`.** `uvx --from shellcheck-py==<catalog.toml [ci.tools] shellcheck>
   shellcheck --rcfile <paczka>/configs/shellcheckrc --format json1`. Obraz `uv` kroku standardu ma `uvx`, więc krok
   niczego nie instaluje (inaczej niż node dla ESLint, ADR 0007); pierwsze uruchomienie pobiera wheel z binarką do
   cache uv. Checker zostaje stdlib-only, pin jest w jednym miejscu (`[ci.tools]`). `--no-shellcheck` wyłącza pomiar.
2. **Config jest częścią paczki.** `configs/shellcheckrc` -> `.shellcheckrc` w roocie repo ze skryptami shella przez
   `standard sync`; zmieniona albo brakująca kopia = dryf R8. Treść: `source-path=SCRIPTDIR`,
   `external-sources=true` (śledzi `source`/`.` plików obok skryptu), bez `disable=`: pełny domyślny zestaw reguł
   shellcheck na wszystkich poziomach (`style` w górę). Checker podaje plik z paczki przez `--rcfile`, więc
   zagnieżdżone `.shellcheckrc` w repo nic nie wyciszają; kopia w repo służy edytorom.
3. **Wyniki to zwykłe naruszenia.** Jedno R8 per (plik, kod SC), klucz `shellcheck:SCnnnn`, wartość = liczba uwag,
   linia i treść pierwszej. Baseline zamraża liczbę (zapadka per plik i kod, nie per linia), działają `[[exceptions]]`
   R8 (ścieżka wyłączona z R8 nie jest lintowana) i diff guard. R7: dopisany komentarz `# shellcheck disable=` to
   wyciszenie jak `noqa`.
4. **Bez narzędzia nic nie udaje pomiaru.** Brak `uvx`, błąd pobrania albo kod wyjścia >= 2 = jedno naruszenie
   `UNMEASURED` z kluczem `shell:R8` i przyczyną; zapisany dług `shellcheck:` jest trzymany (nie "stale", `--shrink`
   go nie usuwa), jak JS bez node (ADR 0007) i Kotlin bez raportu (ADR 0008).
5. **R3/R4 shella zostają niemierzone, jawnie.** Lizard i żaden inny analizator w paczce nie parsuje funkcji basha;
   nie zgadujemy ich długości regexem. Wpis `UNMEASURED shell` zostaje (bez zapadki na liczbę plików, ADR 0006) i
   jego komunikat mówi wprost: "no R3/R4 analyser parses shell functions; shellcheck measures R8 only".
6. **Skrypt = rozszerzenie albo shebang.** `.sh`/`.bash` oraz plik bez rozszerzenia (i nie ukryty), którego pierwsza
   linia to shebang `sh`/`bash`/`dash`/`ksh` (także `/usr/bin/env [-S] bash`). Takie pliki dostają R2, wpis
   `UNMEASURED shell`, shellcheck i diff guard. `zsh` nie jest liczony: shellcheck go nie zna.
7. **Dług w baseline repo** (3a z ADR 0006): po podbiciu `STANDARD_REF` repo robi `standard sync` (`.shellcheckrc`) i
   `standard baseline`. Ten krok nie podbija pinu w żadnym repo.

## Pomiar na realnych repo (2026-12-15, shellcheck 0.11.0, klony lokalne, bez commitów)

| Repo | skrypty (bez rozszerzenia) | pliki z uwagami | grupy R8 | uwagi |
| --- | --- | --- | --- | --- |
| ObsidianHermes | 22 (1) | 10 | 16 | 33 |
| InfraAutomation | 15 (11) | 8 | 14 | 18 |
| home | 3 (0) | 2 | 7 | 16 |
| cori-nadzorca | 3 (1) | 2 | 2 | 2 |
| 3drun, atlas, forsped-www, hankasmietanka-www, nauka, piotr-www, snake, Forsped | po 1-2 | 0 | 0 | 0 |
| cori-android (`gradlew`), maszynownia (`bin/masz`) | 1 (1) | 0 | 0 | 0 |

Najczęstsze kody: SC2086 (cytowanie), SC2046, SC2164 (`cd` bez `|| exit`), SC2154, SC2016. Czas `standard check
--no-eslint` z shellcheck na ObsidianHermes i home: około 5 s (cache uv ciepły).

## Luki (nie mierzone tym ADR)

- **R3/R4 shella** - patrz pkt 5.
- **zsh i inne powłoki** spoza sh/bash/dash/ksh - poza zasięgiem shellcheck; `.zsh` nie jest też na liście języków
  `UNMEASURED` (ADR 0006), więc takie pliki nie są dziś ani mierzone, ani zgłaszane.
- **Skrypty `bin/` monorepo ObsidianHermes** mają żywe kopie w `/opt/data/scripts`; ich uwagi trafią do baseline
  przy podbiciu pinu, poprawki to osobny krok.
