---
status: accepted
---

# ADR 0010: HTML/CSS - html-validate i stylelint ze wspólnego zestawu node jako R8

Status: accepted (Piotrek, T-268 krok 5: narzędzia jako pakiety w kroku CI, checker stdlib-only, configi
`htmlvalidate.standard.json` i stylelint z `stylelint-config-standard` rozdawane przez `standard sync`, dryf R8, wpis
w `catalog.toml`, dług w baseline bez zapadki na liczbę plików; R1/R3/R4 nie dotyczą HTML/CSS, inline `<script>` jako
opisana luka); implementacja CORI 2026-12-15.
Data: 2026-12-15.

## Kontekst

Od ADR 0006 pliki `.html`/`.css` mają tylko R2 (rozmiar). Nic nie łapało zepsutego HTML (niezamknięte i źle
zagnieżdżone elementy, zdublowane `id`/atrybuty, brak `alt`/`lang`, przyciski bez typu) ani CSS (błędy składni,
nieznane własności i jednostki, puste bloki, sprzeczna specyficzność). Strony repo `*-www`, `nauka`, `atlas` i in. są
pisane ręcznie albo przez agentów, bez lintu.

Ryzyko, przed którym chroni: strona lub arkusz z błędem, który przeglądarka cicho "naprawia" inaczej, niż autor
zamierzał (zła struktura DOM, ignorowana reguła CSS, niedostępny formularz), a standard jest zielony. Mierzone przez:
liczbę uwag html-validate / stylelint per (plik, reguła) jako R8, z zapadką.

## Decyzja

1. **Jeden zestaw node dla trzech linterów.** `configs/eslint-ci` przemianowany na `configs/node-kit`
   (`eslint_ci.py` -> `node_kit.py`, `EslintError` -> `KitError`): ten sam `package.json` + `package-lock.json` przypina
   ESLint i parsery (ADR 0007) oraz `html-validate` 11.29.0, `stylelint` 18.2.0 i `stylelint-config-standard` 41.1.0.
   Jedno `npm ci --ignore-scripts` na hash locka do `~/.cache/pioxolotl-standard/node-kit-<hash>`, jeden krok
   instalacji node w CI: `uv tool install nodejs-wheel==24.19.0`, gdy `standard tools --json` mówi `eslint`, `html`
   albo `css`. Node 24.19.0 spełnia `engines` obu nowych pakietów. Checker zostaje stdlib-only.
2. **Runner w paczce.** `configs/node-kit/web-lint.mjs` dostaje listę plików na stdin i config z paczki, zwraca JSON
   `{file, rule, line, message}`. Liczy się wyłącznie config z paczki (jak `noInlineConfig` ESLint w ADR 0007):
   html-validate przez `StaticConfigLoader` (żaden `.htmlvalidate.json` repo nie jest czytany), stylelint z `config`
   podanym wprost, `ignorePath` na nieistniejący plik (`.stylelintignore` repo nie działa) i `ignoreDisables`.
   Dyrektywy `<!-- [html-validate-...] -->` są przed lintem zamieniane na zwykły komentarz (ta sama długość, numery
   linii się zgadzają).
3. **Configi rozdawane przez `sync`, dryf R8.** `htmlvalidate.standard.json` (`extends: html-validate:recommended`)
   trafia do roota repo z ręcznie pisanym `.html`, `stylelint.standard.json` (`extends: stylelint-config-standard`) do
   repo z `.css`. Kopia w repo służy edytorom i lokalnemu uruchomieniu; zmieniona albo brakująca = dryf R8 jak
   `.shellcheckrc` (ADR 0009). Preset `recommended`, nie `standard`: preset `standard` html-validate to węższy
   zestaw samej poprawności (bez reguł stylu i dostępności jak `doctype-style`, `void-style`, `no-inline-style`,
   `no-trailing-whitespace`, `wcag/*`). `recommended` odpowiada `stylelint-config-standard`, który też zawiera styl;
   dług idzie do baseline. Zawężenie do `standard` = zmiana jednego pliku w paczce (decyzja Piotrka).
4. **Wyniki to zwykłe naruszenia.** Jedno R8 per (plik, reguła), klucz `html-validate:<reguła>` /
   `stylelint:<reguła>` (błąd składni CSS: `stylelint:CssSyntaxError`), wartość = liczba uwag, linia i treść pierwszej.
   Baseline zamraża liczbę, działają `[[exceptions]]` R8 (ścieżka wyłączona z R8 nie jest lintowana) i diff guard.
   R7: dopisany komentarz `stylelint-disable...` albo `[html-validate-disable...]` to wyciszenie jak `noqa`, choć
   checker i tak go ignoruje (edytor i lokalny lint go słuchają).
5. **Bez narzędzia nic nie udaje pomiaru.** Brak node/npm, błąd `npm ci`, wyjątek albo timeout lintera = jedno
   `UNMEASURED` z kluczem `html:R8` / `css:R8` i przyczyną; zapisany dług danego lintera jest trzymany (nie "stale",
   `--shrink` go nie usuwa), jak shellcheck (ADR 0009). `--no-html-css` wyłącza oba lintery w `check`/`baseline`.
6. **R1/R3/R4 nie dotyczą, jawnie.** HTML i CSS nie mają modułów, importów kodu ani funkcji. Nie dopisujemy ich do
   listy `UNMEASURED` (ADR 0006: to nie jest dług, który da się spłacić), ale każde uruchomienie na repo z HTML/CSS
   wypisuje notkę: "HTML/CSS: R2 + R8 measured; R1/R3/R4 not applicable, no modules or functions in markup/styles".
7. **Pliki:** ręcznie pisane `.html` i `.css` (`is_hand_written`: bez nagłówka `<!-- generated` / `/* generated`, poza
   `node_modules`, `dist`, `build` i in. z `SKIP_DIRS`). `.htm`, `.scss`, `.less` i szablony w innych rozszerzeniach
   nie są lintowane (w repo objętych standardem ich nie ma).
8. **Dług w baseline repo** (3a z ADR 0006): po podbiciu `STANDARD_REF` repo robi `standard sync` (dwa configi) i
   `standard baseline`. Ten krok nie podbija pinu w żadnym repo.

## Pomiar na realnych repo (2026-12-15, kopie `git archive origin/master`, bez commitów, node 26 lokalnie)

Liczby: pliki / uwagi / grupy R8 (plik, reguła), czyli wpisy baseline po adopcji.

| Repo | HTML | CSS | najczęstsze |
| --- | --- | --- | --- |
| 3drun | 2 / 111 / 11 | 5 / 81 / 32 | text-content, multiple-labeled-controls; no-descending-specificity |
| atlas | 30 / 96 / 47 | 3 / 152 / 19 | attribute-allowed-values, no-dup-attr (szablony Jinja); no-descending-specificity |
| client-www | 0 | 1 / 4 / 3 | rule-empty-line-before |
| forsped-www | 2 / 2 / 2 | 1 / 22 / 6 | doctype-style; alpha-value-notation |
| hankasmietanka-www | 7 / 9 / 9 | 6 / 50 / 29 | doctype-style; rule-empty-line-before |
| home | 1 / 8 / 2 | 1 / 24 / 9 | void-style; rule-empty-line-before |
| nauka | 44 / 101 / 74 | 2 / 48 / 22 | unique-landmark, doctype-style; rule-empty-line-before |
| odplyw | 2 / 4 / 2 | 1 / 20 / 8 | wcag/h32; at-rule-empty-line-before |
| piotr-www | 22 / 52 / 35 | 3 / 126 / 33 | unique-landmark, doctype-style; at-rule-empty-line-before |
| snake | 1 / 6 / 3 | 1 / 97 / 9 | no-implicit-button-type; alpha-value-notation |
| turystyka | 3 / 1229 / 30 | 1 / 10 / 7 | no-trailing-whitespace (pobrany `data/raw/*.html`); color-hex-length |
| Forsped (Pioxolotl) | 22 / 2042 / 63 | 9 / 512 / 49 | wcag/h63, no-inline-style; alpha-value-notation |

Czas jednego lintera na repo: 1-4 s przy ciepłym cache zestawu. Wiele uwag to styl (wielkość liter `DOCTYPE`, puste
linie w CSS, notacja kolorów) - poprawialne automatycznie (`stylelint --fix`), ale to osobny krok w każdym repo.

## Luki (nie mierzone tym ADR)

- **Inline `<script>` w HTML.** JS wewnątrz `<script>` bez `src=` (poza blokami danych JSON/importmap/template) nie
  jest lintowany przez nikogo: ani R3/R4 (ESLint kit czyta tylko pliki `.js/.ts/.svelte`), ani R8. Checker wypisuje
  notkę z liczbą i przykładami takich plików (w pomiarze: Forsped 8 szablonów, turystyka 1 pobrany plik). Rozwiązanie
  (np. `eslint-plugin-html` w zestawie) wymaga osobnej decyzji: nowa zależność i nowy dług R3/R4.
- **Inline `style=` i `<style>`** są sprawdzane tylko regułą `no-inline-style` html-validate, nie stylelintem.
- **Szablony** (Jinja w atlas i Forsped) są lintowane jak HTML; składnia `{{ }}`/`{% %}` daje część uwag
  (np. `attribute-allowed-values`). Repo może wyłączyć katalog szablonów z R8 przez `[[exceptions]]` (decyzja Piotrka).
- **Pobrane dane HTML** (turystyka `data/raw/`) nie są "generated" w rozumieniu nagłówka; wyłączenie przez
  `[[exceptions]]` R8 albo nagłówek - decyzja przy adopcji w repo.
- **`.htm`, `.scss`, `.less`, `.vue`** - poza zasięgiem (pkt 7).
- **Uruchomienie w CI na node 24.19.0** sprawdzone tylko testami tego repo; pomiar realnych repo był lokalnie na node 26.
