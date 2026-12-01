- R1 modules are directories under the package roots; no imports between modules (roles: shared, core+ADR, root, migrations).
- R2 files <= 400 lines (tests <= 600); migrations and `generated` files are exempt. A file that cannot be split gets a header
  comment `standard: R2 <reason>` (up to 1000 lines) - only with Piotrek's decision.
- R3 Python functions <= 50 lines (front: ESLint max-lines-per-function).
- R4 cyclomatic complexity <= 12 (ruff C90 / ESLint complexity).
- R5 code, comments and names in English; Polish only in declared UI text files.
- R6 only critical tests: each has `Defect: ...` and an assertion (a test must be able to fail).
- R7 no new noqa/type: ignore/eslint-disable/skip/.only/exceptions/R2 markers/baseline growth without Piotrek's decision.
- R8 shared tooling (ruff, mypy strict, ESLint config) synced by `standard sync`; dev tools pinned exactly.
- R9 dependencies must be registered in the catalog with a purpose; one library per purpose.
  Run `uvx --from git+https://github.com/PioxolotlHermes/standard standard check` before every commit; over a limit = split.
- Security: CI scans lockfiles (osv-scanner), secrets (gitleaks) and base images (trivy); fixable HIGH/CRITICAL and secrets fail - fix by
  bumping, ignore only via `security-ignore.toml` (id, reason, expires; secret false positives: kind = "false-positive").
