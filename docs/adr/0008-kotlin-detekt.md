---
status: accepted
---

# ADR 0008: Kotlin - detekt + ktlint w istniejącym jobie Gradle repo, raport SARIF czytany przez checker

Status: accepted (Piotrek, T-268 krok 3: detekt/ktlint w już istniejącym jobie Gradle repo Kotlina, nie w grubym
obrazie; checker stdlib-only; dług nowego języka w baseline, potem tylko `--shrink`; progi LongMethod 50,
CyclomaticComplexMethod 12); implementacja CORI 2026-12-15.
Data: 2026-12-15.

## Kontekst

Po ADR 0006 Kotlin (`.kt`, `.kts`) ma tylko R2 i jeden wpis `UNMEASURED kotlin` na repo. Jedyne repo z Kotlinem to
`cori-android` (85 plików: 82 `.kt`, 3 `.kts`), z jobem Gradle na obrazie `android-sdk` z JDK. Checker nie może
uruchamiać JVM (stdlib-only), a krok standardu (`uv`) nie ma Javy.

Ryzyko, przed którym chroni: zielony standard nad funkcjami Kotlina, których długości i złożoności nikt nie mierzy,
oraz rozjechane formatowanie. Mierzone przez: R3 (`LongMethod`, `allowedLines`) i R4 (`CyclomaticComplexMethod`,
`allowedComplexity`) z detekt oraz reguły ktlint (wrapper detekt) jako R8, z limitami repo (`Limits`).

## Decyzja

1. **detekt mierzy w jobie Gradle repo, checker czyta raport.** Repo rejestruje zwykłe zadanie `JavaExec` na
   `dev.detekt.cli.Main` (konfiguracja Gradle z `dev.detekt:detekt-cli` + `dev.detekt:detekt-rules-ktlint-wrapper`,
   wersja z `catalog.toml [ci.tools] detekt`), uruchamiane osobnym wywołaniem `./gradlew` w istniejącym kroku (osobna
   JVM). Bez pluginu Gradle detekt: CLI w trybie domyślnym (bez type resolution) nie wiąże się z wariantami Androida.
   Zadanie pisze `build/standard/detekt.sarif` i nigdy nie failuje (`--fail-on-severity Never`); o wyniku decyduje
   `standard check` w kroku po nim (`depends_on`).
2. **Config jest częścią paczki** (`configs/detekt.standard.yml`, kopiowany przez `standard sync` do roota repo z
   Kotlinem, z `allowedLines`/`allowedComplexity` z `Limits` repo). Włączone tylko `LongMethod`,
   `CyclomaticComplexMethod` i zestaw `ktlint` (`--build-upon-default-config`, reszta reguł detekt wyłączona).
   Zmiana configu bez `standard sync` = dryf R8, jak przy ruff/ESLint.
3. **Wyniki to zwykłe naruszenia.** `LongMethod` -> R3, `CyclomaticComplexMethod` -> R4 (klucz = nazwa funkcji,
   wartość = liczba z komunikatu, zapadka po maksimum); ktlint -> R8 per (plik, reguła ktlint) z liczbą wystąpień
   jako wartością. Działają na nie `[[exceptions]]`, baseline i diff guard.
4. **Bez raportu nic nie udaje pomiaru.** Brak albo nieczytelny `build/standard/detekt.sarif` (albo SARIF innego
   narzędzia) = pliki Kotlina zostają `UNMEASURED kotlin` z przyczyną, a zapisany dług R3/R4/ktlint Kotlina jest
   trzymany (nie jest "stale", `--shrink` go nie usuwa).
5. **Dług w baseline repo** (3a z ADR 0006): po podbiciu `STANDARD_REF` repo robi `standard sync`, uruchamia detekt i
   `standard baseline`; wpis `UNMEASURED kotlin` znika, a naruszenia detekt/ktlint trafiają do baseline.

## Wersja

`2.0.0-alpha.8` (linia `dev.detekt`). Ostatnia stabilna `io.gitlab.arturbosch.detekt:1.23.8` jest z 2025-02, a repo jest na
Kotlinie 2.4.21; POM wrappera 2.0.0-alpha.8 ciągnie Kotlin 2.5.0
analysis API i ktlint 2.0.0. Klucze progów w 2.0 to `allowedLines`/`allowedComplexity` (1.x: `threshold`). Alpha jest
pinowana dokładnie; podbicie = `[ci.tools]` + `libs.versions.toml` repo.

## Luki (nie mierzone tym ADR)

- **R1 dla Kotlina** - checker ma importy tylko Pythona i TS/JS. W `cori-android` moduły to katalogi pod
  `pl.maszlanka.cori` (`data`, `sensors`, `ui`, `voice` + root `CoriApp`/`MainActivity`); `data` to liść, ale są
  importy `ui` -> `sensors`/`voice`, `sensors` -> `ui`, `voice` -> `ui` (cykle). Osobny krok.
- **R9/R10 dla Gradle** - osv-scanner v2.7.1 (`[ci.tools]`) na `cori-android`: `-L gradle/libs.versions.toml` ->
  "could not determine extractor suitable to this file", `-r` po repo -> "No package sources found". Na próbnym
  `gradle.lockfile` (okhttp 4.9.0) znajduje pakiet i podatność. Zależności Kotlina nie są skanowane, dopóki repo nie
  włączy dependency locking Gradle; katalog R9 ich nie zna. Osobny krok.
- **R6 (JUnit)** - checker nie czyta testów Kotlina (`Defect:`), osobny krok.
