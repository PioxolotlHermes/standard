# Decyzje architektoniczne (ADR)

Indeks decyzji repo `standard`. Nowa decyzja = kolejny numer `NNNN-<slug>.md` i wiersz poniżej.

- [0001 - narzędzia bezpieczeństwa komponentów](0001-security-tooling.md) - accepted, 2026-11-28 (T-138): osv-scanner, gitleaks, trivy, `standard security-gate`.
- [0002 - progi per repo](0002-threshold-overrides.md) - accepted, 2026-11-28 (T-138): `[overrides.<R>]` z `reason` i `adr`.
- [0003 - rewizja R6 i R2](0003-r6-r2-revision.md) - accepted, 2026-11-30: bez stosunku linii testów, test musi mieć asercję; R2 400/600, znacznik `standard: R2`, sufit 1000.
- [0004 - R10 skan obrazu](0004-image-scan-r10.md) - accepted, 2026-12-02 (T-108, T-138): skan zbudowanego obrazu, wyjątki z właścicielem i terminem.
- [0005 - R11 markdown](0005-markdown-r11.md) - accepted in principle (T-226): struktura, linki, kotwice i frontmatter w CI każdego repo.
- [0006 - UNMEASURED i R2 dla kt/sh/html/css](0006-unmeasured-languages.md) - accepted, 2026-12-11 (T-268): bezpiecznik języków bez analizatora R3/R4, dług w baseline per język.
- [0007 - zestaw ESLint w kroku CI](0007-eslint-kit.md) - accepted, 2026-12-11 (T-268 krok 2): R3/R4 dla JS/TS/Svelte poza `[front] dirs` przez ESLint z paczki, node z PyPI `nodejs-wheel`.
- [0008 - Kotlin: detekt + ktlint w jobie Gradle](0008-kotlin-detekt.md) - accepted, 2026-12-15 (T-268 krok 3): R3/R4/ktlint z raportu SARIF joba Gradle repo; luki R1/R9/R6 dla Kotlina.
- [0009 - Shell: shellcheck przez uvx](0009-shellcheck.md) - accepted, 2026-12-15 (T-268 krok 4): R8 per (plik, kod SC) z `shellcheck-py` w `[ci.tools]`, `.shellcheckrc` z `sync`, R3/R4 shella jawnie `UNMEASURED`.
- [0010 - HTML/CSS: html-validate + stylelint w zestawie node](0010-html-css-lint.md) - accepted, 2026-12-15 (T-268 krok 5): R8 per (plik, reguła) z jednego `npm ci` z ESLint, configi z `sync`, R1/R3/R4 jawnie nie dotyczą, inline `<script>` jako luka.
- [0011 - R7: podbicie pinu zamraża dług nowych reguł](0011-pin-bump-baseline.md) - accepted, 2026-12-16 (T-268): wzrost baseline tylko w diffie zmieniającym `STANDARD_REF` i tylko dla klas wpisów, których stary pin nie mierzył (`pin_bump.ERAS`/`PINS`).
