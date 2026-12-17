# Zmiany

Najnowsze na górze. Szczegóły: `git log`, decyzje: [ADR](adr/README.md).

- 2026-12-17: repo pod maszynownią: `.masz/config.toml`, `openspec/config.yaml`, kroki CI `masz-fetch` i `masz` (`masz check` na raporcie JUnit z `tests`), `[markdown] skip` dla delt OpenSpec, frontmatter `status:` w ADR (L6); zmiany tylko przez PR.
- 2026-12-17: własne CI dostaje kroki `guards` (polskie litery tylko w `.md`), `security-deps` (osv-scanner), `security-secrets` (gitleaks), `security-gate` (checker z tego commita) i cron `nightly-full`; `plugin-git` przypięty tag@digest (też w szablonie); szablon kroku pinuje `STANDARD_REF` 26d8cf0; `PINS` zna 078502c i 26d8cf0 (T-252).
- 2026-12-16: R7 przepuszcza wzrost baseline w commicie podbijającym `STANDARD_REF`, tylko dla wpisów reguł, których stary pin nie mierzył (R2 kt/sh/html/css, R3/R4 JS i Kotlin, R8 ktlint/shellcheck/html-validate/stylelint, `UNMEASURED`); wpisy Pythona i starych reguł dalej blokują, nieznany stary pin blokuje (ADR 0011, T-268).
- 2026-12-15: shell pod shellcheck (R8 per plik i kod SC, `uvx --from shellcheck-py==0.11.0.1`), `.shellcheckrc` z `standard sync`, skrypty bez rozszerzenia z shebangiem sh/bash w R2, R7 łapie `# shellcheck disable=`, `--no-shellcheck`; R3/R4 shella dalej `UNMEASURED` (ADR 0009, T-268).
- 2026-12-14: JS/TS/Svelte poza `[front] dirs` mierzone zestawem ESLint z paczki (R3/R4, `(ESLint)`); szablon kroku instaluje node z PyPI `nodejs-wheel` tylko gdy `standard tools --json` ma `eslint: true`; `--no-eslint` (ADR 0007, T-268).
- 2026-12-14: reguła `UNMEASURED` (języki bez analizatora R3/R4: kotlin, shell, js poza `[front] dirs`, inne) i R2 dla `.kt .kts .sh .bash .html .css` (ADR 0006, T-268).
- 2026-12-11: szablon kroku Woodpeckera pinuje `STANDARD_REF` 460ec41 (było 01206b5); indeks ADR i ten plik (T-252).
- 2026-12-09: nazwa HomeAutoLab -> InfraAutomation w dokumentacji (T-094).
- 2026-12-06 - 2026-12-07: katalog R9: pytest-xdist (T-107), qrcode-generator (home C28).
- 2026-12-05: domknięcie luk z przeglądu (T-236): R7 więcej wzorców wyciszeń i pliki nieśledzone, `security-gate` ocenia każdy raport (nieznany CVSS i MAL-* = błąd), bezpieczniejsze `sync`/`init`, heurystyki R6.
- 2026-12-05: R11 markdown - struktura, linki i kotwice offline, frontmatter YAML, `standard fix --rule R11` (ADR 0005, T-226).
- 2026-12-02: R10 skan zbudowanego obrazu w CI, wyjątki z zadaniem i terminem (ADR 0004, T-108).
- 2026-12-01: R6 bez stosunku linii testów, kontrola testów bez asercji; R2 400/600 i znacznik `standard: R2` (ADR 0003); R9 `opentelemetry-*` (T-155).
- 2026-11-29: R7 - nowy wyjątek z istniejącym ADR liczy się jako zdecydowany (T-185).
- 2026-11-28: progi per repo `[overrides.<R>]` (ADR 0002), narzędzia bezpieczeństwa osv-scanner/gitleaks/trivy + `security-gate` (ADR 0001), szablon kroku z własnym venv, roadmapa (T-138, T-169, T-181).
- 2026-11-27: CI tylko na Woodpeckerze (szablon kroku `standard`, uv 0.13.6-trixie po digeście); GitHub Actions usunięte (T-134, T-140).
- 2026-11-25: pierwsza wersja - checker R1-R9, R8 przyjmowanie narzędzi przez baseline, katalog R9 jako rejestr z celami (T-134).
