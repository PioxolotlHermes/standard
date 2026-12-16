# standard - roadmapa

Wspólny standard kodu repo PioxolotlHermes: checker `standard`, konfiguracje, katalog bibliotek, krok Woodpeckera.

Stan na 2026-11-28 (dowody: git, InfraAutomation, zadania).

## Stan

- Używany przez repo przez `STANDARD_REF`; 30 commitów na `master` od 2026-11-25, ostatni 7926d5f (2026-11-28, T-169: diff guard toleruje nie-UTF-8).
- 2026-12-16: R7 dla podbicia pinu - dług reguł nowych w wersji (T-268, ADR 0006-0010) wchodzi do baseline w commicie zmieniającym `STANDARD_REF` (ADR 0011); odblokowuje rollout T-268 w repo aplikacji.
- 2026-12-05: R11 markdown (struktura, linki i kotwice offline, frontmatter YAML; `standard fix --rule R11`, `--external` do nocnego crona), ADR 0005 (T-226). Rollout do repo osobnym etapem.
- 2026-11-28: progi per repo (`[overrides.<rule>]`, ADR 0002), stałe ignorowanie sprawdzonych fałszywych alarmów sekretów, osobny venv kroku.

## Dalej

Tylko pozycje z otwartych zadań (`uv run tasks`, pole `projekt`):

- T-169 diff guard i nie-UTF-8 - kod na `master` (7926d5f), zadanie w eksporcie jeszcze aktywne; do zamknięcia przez właściciela
