# standard - roadmapa

Wspólny standard kodu repo PioxolotlHermes: checker `standard`, konfiguracje, katalog bibliotek, krok Woodpeckera.

Stan na dzień 2026-12-16 (dowody: git, PR-y w `PioxolotlHermes/standard`, zadania).

## Stan

- Używany przez repo przez `STANDARD_REF`; 64 commity na `master` od 2026-11-25, ostatni 078502c (2026-12-16, PR #9).
- 2026-12-16: standard per technologia zamknięty (T-268). Pin 078502c zmergowany w 13 repo: forsped-www, 3drun, hankasmietanka-www, atlas, home, nauka, odplyw, piotr-www, snake, turystyka, ObsidianHermes, cori-android, cori-core.
- 2026-12-16: R7 dla podbicia pinu - dług reguł nowych w wersji (ADR 0006-0010) wchodzi do baseline w commicie zmieniającym `STANDARD_REF` (PR #9, 078502c, ADR 0011).
- 2026-12-16: HTML i CSS pod html-validate i stylelint ze wspólnego zestawu node z ESLint (PR #8, 7029827, ADR 0010).
- 2026-12-15: shell pod shellcheck jako R8 (PR #7, 4c2ea23, ADR 0009).
- 2026-12-15: Kotlin pod detekt i ktlint w jobie Gradle repo, pierwsza adopcja w cori-android (PR #6, e2528b0, ADR 0008).
- 2026-12-14: JS/TS/Svelte poza `[front] dirs` mierzone zestawem ESLint z paczki w kroku CI (PR #5, aeb655e, ADR 0007).
- 2026-12-14: bezpiecznik `UNMEASURED` dla języków bez analizatora i R2 dla `.kt .kts .sh .bash .html .css` (PR #4, 340d76b, ADR 0006).
- Znane luki, opisane w ADR: R1 i R6 dla Kotlina, R9/R10 dla Gradle bez lockfile, R3/R4 dla shella, inline `<script>` w HTML (T-283), Rust (T-284).
- 2026-12-05: R11 markdown (struktura, linki i kotwice offline, frontmatter YAML; `standard fix --rule R11`, `--external` do nocnego crona), ADR 0005 (T-226). Rollout do repo osobnym etapem.
- 2026-11-28: diff guard toleruje nie-UTF-8 w `git diff` (7926d5f, T-169 zamknięte).
- 2026-11-28: progi per repo (`[overrides.<rule>]`, ADR 0002), stałe ignorowanie sprawdzonych fałszywych alarmów sekretów, osobny venv kroku.

## Dalej

Tylko pozycje z otwartych zadań (`uv run tasks`, pole `projekt`):

- T-283 inline `<script>` w HTML poza lintem (9 plików, luka ADR 0010).
- T-284 moduł Rust (clippy, rustfmt), gdy zapadnie decyzja o przepisaniu na Rusta.
