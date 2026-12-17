---
status: accepted
---

# ADR 0003: rewizja R6 (budżet testów) i R2 (rozmiar pliku)

Status: accepted. Data: 2026-11-30. Decyzja: Piotrek (owner).

## Kontekst

- R6 ograniczał linie testów do linii kodu (`test_code_ratio`). Limit wymuszał kasowanie testów, nie ich poprawianie - np. w
  repo `home` commit „delete tests without a Defect… shrink baseline". Wartościowe testy znikały, żeby zmieścić się w stosunku.
- R2 (200 linii kodu, 300 testów) wymuszał sztuczne podziały, np. `pl.ts` → `pl-panel.ts`, a pliki danych i tak dostawały
  wyjątki około 400 linii na liście `[[exceptions]]`, która jest daleko od pliku i nie mówi nic o powodzie przy czytaniu kodu.

## Decyzja

Piotrek: „1a ale nie przesadzaj z testami bo powstają testy nie testujące niczego" oraz „2a ale pewnie jakieś pliki będą
wymagały wyjątków może znacznik na początku pliku z uzasadnieniem czy coś".

1. R6: usunięty limit stosunku linii testów do kodu (`check_budget`, `[overrides.R6] test_code_ratio`, wpis baseline
   `R6 budget`). Zostaje wymóg `Defect:` w każdym teście.
2. R6: nowa kontrola „test bez asercji" - test musi móc nie przejść (`test X has no assertion (R6: a test must be able to
   fail)`). Python (AST): `assert`, `pytest.raises/warns/fail`, `self.assert*`/`self.fail`, wywołanie helpera `assert_*`,
   `check_*`, `expect_*`. JS/TS: w bloku `test(`/`it(` `expect`, `assert*`, `check*` (wywołanie, nie `.check()`),
   `toHaveScreenshot`. Baselinowalne jak reszta R6.
3. R2: domyślny limit pliku 400 linii, testów 600 (override w `standard.toml` według ADR 0002 nadal możliwy).
4. R2: znacznik w pierwszych 5 liniach pliku, w dowolnym stylu komentarza (`#`, `//`, `/* */`, `<!-- -->`):
   `standard: R2 <uzasadnienie>` (min. 15 znaków). Plik ze znacznikiem nie podlega limitowi 400/600, ma twardy sufit 1000
   linii. Znacznik bez uzasadnienia to naruszenie R2. `standard check` wypisuje każdy znacznik z uzasadnieniem na każdym
   runie. Dodanie znacznika w diffie to naruszenie R7 (jak nowy wyjątek) - wymaga decyzji Piotrka.
   `[[exceptions]]` dla R2 nadal działają, ale zalecany jest znacznik.

## Konsekwencje

- Repo aplikacji po podbiciu SHA usuwają `[overrides.R6]` i wpis baseline `R6 budget`; do tego czasu checker tylko
  ostrzega (`WARNING R6 test_code_ratio removed (ADR 0003), delete the override`), nie przerywa CI.
- Wyjątki R2 z `standard.toml` zamieniają się na znaczniki w nagłówkach plików (z decyzją Piotrka na każdy).
- Istniejące testy bez asercji wchodzą do baseline repo (może tylko maleć) albo dostają asercję.
- ESLint `max-lines` = tylko sufit 1000 (dla kodu i testów); limity 400/600 i znaczniki egzekwuje checker (R2 obejmuje
  też pliki front), więc znacznik działa tak samo w Pythonie i we froncie.
