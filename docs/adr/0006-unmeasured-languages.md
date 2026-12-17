---
status: accepted
---

# ADR 0006: UNMEASURED - bezpiecznik języków bez analizatora i R2 dla kt/sh/html/css

Status: accepted (Piotrek, 2026-12-11, T-268 "standard per technologia": decyzje 1a, 3a, 4b); implementacja CORI
2026-12-14. Data: 2026-12-14.

## Kontekst

Checker wczytywał tylko `.py`, `.svelte` i JS/TS (`CODE_EXT`). R3 (funkcja <= 50 linii) mierzy sam checker tylko dla
Pythona; R3/R4 dla JS/TS daje ESLint (`eslint.standard*.js`, źródła z `[front] dirs`), R4 dla Pythona ruff C90. Każdy
inny język (Kotlin w cori-android, skrypty shell, strony HTML/CSS, JS poza katalogiem frontu) był niewidoczny: zielony
`standard check` nad kodem, którego nic nie mierzy.

Ryzyko, przed którym chroni: zielony standard nad kodem, którego żadne narzędzie nie mierzy. Mierzone przez: liczbę
śledzonych plików kodu per język bez analizatora R3/R4.

## Decyzja

1. **1a - pierwszy krok to bezpiecznik i rozmiar pliku.** Nowa reguła `UNMEASURED`: jedno naruszenie na język
   (`kotlin` `.kt .kts`, `shell` `.sh .bash`, `js` dla JS/TS/Svelte poza każdym `[front] dirs`, oraz języki nieznane
   checkerowi: `csharp`, `powershell`, `go`, `rust`, `java`, `ruby`, `php`, `c`, `cpp`, `swift`, `lua`, `perl`,
   `scala`, `dart`), z liczbą plików i przykładowymi ścieżkami. Python, HTML i CSS nie są "niemierzone" (R1/R3/R4 nie
   dotyczą HTML/CSS, a R2 je mierzy). Pomijane: pliki generowane, migracje, `SKIP_DIRS`, ścieżki z `[[exceptions]]`
   zarówno dla R3, jak i R4. Kolejne kroki (JS bez npm, detekt/ktlint, shellcheck, html-validate/stylelint) - później.
2. **R2 dla `.kt .kts .sh .bash .html .css`** z tymi samymi `Limits` (400/600, znacznik `standard: R2`, sufit 1000).
   Te pliki czyta tylko R2 (osobny zbiór `SIZE_ONLY_EXT`), więc R1, R3, R5, R6 i R9 ich nie widzą - polskie strony HTML
   nie wywołują R5. Kotlin w `src/test/`, `src/androidTest/` lub `*Test.kt` to test. Nagłówki `<!-- generated` i
   `/* generated` oznaczają plik generowany. R7 pilnuje dodanego znacznika R2 i nagłówka generated także w tych plikach.
3. **3a - dług nowych języków idzie do baseline repo** (`standard-baseline.json`, zapadka, która tylko maleje).
   `UNMEASURED` jest kluczowane językiem bez zapadki na liczbę plików: kolejny skrypt w języku już w baseline zostaje
   zielony, nowy język jest błędem. Język z baseline jest wypisywany przy każdym `standard check`
   (`UNMEASURED <język> (baselined): ...`), więc zielony wynik nie milczy. `standard baseline --shrink` usuwa wpis, gdy
   język jest już mierzony albo zniknął.
4. **4b - bez specjalnych wyłączeń**: tylko istniejące mechanizmy (`[[exceptions]]`, generated, migracje).

## Konsekwencje

- Przy następnym podbiciu `STANDARD_REF` repo z Kotlinem, shellem, JS bez ESLint albo dużymi plikami HTML/CSS będą
  czerwone, dopóki `standard baseline` nie dopisze wpisów `UNMEASURED` i `R2`.
- Do decyzji: 1b - zapadka na liczbę plików niemierzonego języka (dziś jej nie ma, żeby nie blokować zwykłej pracy).
- Wpis `UNMEASURED` znika dopiero z analizatorem dla języka (kolejne kroki T-268).
