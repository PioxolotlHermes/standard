---
status: accepted
---

# ADR 0007: zestaw ESLint w kroku CI - R3/R4 dla JS/TS/Svelte poza `[front] dirs`

Status: accepted (Piotrek, 2026-12-11, T-268 krok 2: narzędzia jako paczki w istniejącym kroku CI, checker zostaje
stdlib-only, dług nowych języków w baseline, bez zapadki na liczbę plików); implementacja CORI 2026-12-14.
Data: 2026-12-14.
Zmiana (ADR 0010): katalog zestawu to `configs/node-kit` (dawniej `configs/eslint-ci`), ten sam lock przypina też
html-validate i stylelint.

## Kontekst

Po ADR 0006 JS/TS/Svelte poza każdym `[front] dirs` jest `UNMEASURED js`: R3/R4 dla JS mierzy tylko ESLint repo
(`eslint.standard*.js` w katalogu frontu z własnym `package.json`). Repo bez npm (strony statyczne, skrypty w `static/`,
`site/js`, `assets/`) nie miały czym tego mierzyć, a dokładanie każdemu z nich `package.json` + ESLint to osobny
projekt na repo.

Ryzyko, przed którym chroni: zielony standard nad JS, którego funkcji nikt nie mierzy (długość, złożoność). Mierzone
przez: R3 (`max-lines-per-function`) i R4 (`complexity`) z ESLint na tych plikach, z limitami repo (`Limits`).

## Decyzja

1. **Zestaw ESLint jest częścią paczki `standard`** (`src/standard/configs/eslint-ci/`): `package.json` +
   `package-lock.json` (eslint 10.17.0, `@typescript-eslint/parser` 8.75.0 z typescript 6.0.3 - zakres peer
   typescript-eslint `<6.1.0`, `svelte-eslint-parser` 1.13.0 ze svelte 5.61.0) i `eslint.standard.ci.mjs`. Konfiguracja
   tylko mierzy: `max-lines-per-function` (fizyczne linie, bez limitu w testach - te same globy co configi frontu) i
   `complexity`; limity przychodzą z `Limits` repo przez zmienne środowiska, komentarze `eslint-disable` są ignorowane
   (wyjątki tylko w `[[exceptions]]`, jak w każdej regule).
2. **Checker zostaje stdlib-only.** `standard check` / `standard baseline` biorą `node` i `npm` z `PATH`, instalują
   zestaw raz na hash locka (`npm ci --ignore-scripts` do `~/.cache/pioxolotl-standard/eslint-<hash>`) i uruchamiają
   ESLint na plikach, które dziś dałyby `UNMEASURED js` (paczkami po 400). Wyniki ESLint to zwykłe naruszenia R3/R4
   (`(ESLint)` w komunikacie, klucz baseline = nazwa funkcji, nienazwane = `(anonymous)`, zapadka po maksimum).
   Plik, którego ESLint nie sparsował, zostaje niemierzony (`UNMEASURED js` z przyczyną). Wyjście ESLint 2 albo błąd
   `npm ci` = exit 2 (błąd konfiguracji, nie zielony wynik). `--no-eslint` wyłącza zestaw.
3. **Node jako paczka w istniejącym kroku CI (uv + node).** Szablon `woodpecker-standard-step.yaml` najpierw pyta
   `standard tools --json` (nowe pole `eslint`: repo ma JS/TS/Svelte poza `[front] dirs`) i tylko wtedy robi
   `uv tool install nodejs-wheel==24.19.0` (PyPI, node + npm, MIT) do `/tmp/standard-tools/bin` i dopisuje go do
   `PATH`; potem `standard check`. Bez osobnego obrazu i bez kroku `node:*`. Wersje: `catalog.toml [ci.tools]` (`node`,
   `eslint`), test pilnuje zgodności katalogu, locka, szablonu i `.woodpecker.yaml`.
4. **Bez node nic nie udaje pomiaru.** Gdy `node`/`npm` nie ma w `PATH`, `UNMEASURED js` zostaje z dopiskiem
   "node/npm not on PATH". Zapisany w baseline dług R3/R4 tych plików jest wtedy trzymany (nie jest "stale" i
   `baseline --shrink` go nie usuwa) - notatka w wyniku mówi, ile wpisów nie było sprawdzonych.
5. **Dług zostaje w baseline repo** (3a z ADR 0006): po podbiciu `STANDARD_REF` repo robi `standard baseline`, wpis
   `UNMEASURED js` znika przez `--shrink`, a nowe R3/R4 trafiają do baseline jako wpisy per funkcja. Pliki vendorowane
   (np. `*.min.js`) wyłącza się `[[exceptions]]` dla R3 i R4 (4b z ADR 0006) - wtedy ESLint ich nie czyta.

## Konsekwencje

- Pomiar na kopiach repo (2026-12-14, origin/master, zestaw z tego ADR, liczba komunikatów ESLint): nauka 17 plików /
  10, odplyw 12 / 223, turystyka 7 / 224 (w tym `assets/echarts.min.js`), hankasmietanka-www 29 / 7, piotr-www 3 / 0,
  3drun 6579 / 1716 (69 s, bez błędów parsowania), atlas 356 naruszeń R3/R4 z ESLint, z
  tego 348 w vendorowanym `src/atlas/static/vendor/cytoscape-3.34.4.min.js`. Do zrobienia w repo przy podbiciu `STANDARD_REF`: `[[exceptions]]` dla vendorów i baseline.
- Koszt CI: `uv tool install nodejs-wheel` (lokalnie ok. 5-45 s, zależnie od cache) + `npm ci` zestawu (ok. 120
  paczek) w repo z plain JS; repo bez takich plików nie instalują nic.
- Repo z własnym ESLint w `[front] dirs` bez zmian - ESLint repo zostaje (rozpoznanie T-268).
- Zmiana wersji ESLint/parserów = nowy lock w `configs/eslint-ci` + `[ci.tools]`; repo dostaje ją z podbiciem
  `STANDARD_REF`.
