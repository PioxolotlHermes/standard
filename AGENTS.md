# standard - agent notes

Shared code standard for all PioxolotlHermes repos: checker (`src/standard/`, stdlib only), tool configs and library
catalog (`src/standard/configs/`, symlinked as `configs/`), templates (`templates/`, Woodpecker step:
`templates/woodpecker-standard-step.yaml`).

- Setup/run: `export PATH=/opt/data/.local/bin:$PATH`; `uv sync`, `uv run pytest`, `uv run ruff check .`,
  `uv run ruff format --check .`, `uv run mypy`, `uv run standard check`.
- This repo obeys its own standard (empty baseline). Over a limit = split the module, never raise a limit. A file that
  cannot be split may carry a `standard: R2 <reason>` header comment (ADR 0003, ceiling 1000 lines); never add one without
  Piotrek's decision (R7 flags it).
- Thresholds and the rule set change only on Piotrek's decision. A repo may deviate only via `[overrides.<rule>]` in its
  `standard.toml` with `reason` + existing `adr` (ADR 0002); never add one without Piotrek's decision. Limits flow through
  `Limits` (`src/standard/overrides.py`), never as constants. The library catalog is a register: add a library with a
  `purpose` in a commit to `catalog.toml` (a second one for the same purpose needs `duplicate_of_ok`).
- Tests are critical-only: each docstring states the defect it catches (`Defect: ...`, the checker rejects an empty
  one; here it opens the docstring by convention) and each test asserts something.
  In tests write the marker text concatenated (`"standard" + ": R2 ..."`) so R7 does not flag the test file itself.
- Runtime dependencies: none (stdlib). Dev tools pinned with `==`.
- Changing `src/standard/configs/*` changes every repo after its next `standard sync` + SHA bump; it goes through a PR
  (see Maszynownia below), CI must be green.
- Code, comments, commits in English; markdown for people may be Polish.
- Security scans: `src/standard/security_gate.py` + `templates/woodpecker-security-step.yaml`, ADR `docs/adr/0001-security-tooling.md`;
  scanner versions live in `catalog.toml` `[ci.tools]` (bump tag and digest together).

## Maszynownia (change process)

The repo is under maszynownia (`.masz/config.toml`; tool version = `MASZ_REF` in the `masz` step of `.woodpecker.yaml`).

- Every change goes through a PR, never a push to master. A behaviour change (K2, K3; `src/**` incl. configs and
  templates) goes through the stages `zmiana` -> `plan` -> `buduj` -> `zamknij` of the maszynownia plugin pinned to
  `MASZ_REF`; docs, tests and refactors without a behaviour change (K1) are a plain PR. Classes: ADR 0007 of maszynownia.
- The owner accepts by an answer in the conversation channel; the orchestrator records it with `masz akceptuj ...
  --dowod` outside the stage session. Merging a PR is not an acceptance.
- Never edit accepted change files (`proposal.md`, deltas, `design.md`, `akceptacja.yaml`). `openspec/specs/` changes
  only by archiving an accepted change (`openspec archive`), never directly.
- A scenario test carries the marker `spec: <ID>` in its docstring; never `skip` a test with a marker.
- A built change (all tasks ticked) is closed in the same PR, before the merge.
- Before a push: `masz check --base origin/master --local`; CI runs it with `--junit .masz/tmp/junit.xml`.
- The `MASZ_REF` pin is bumped by its own PR (K3 "bramki"; `[klasy] agent_scala_k3` is empty here, so it needs the
  owner's consent), never a commit inside a change PR.
- Closing allows only the failures listed in [README.md](README.md#znane-błędy-lokalne) "Znane błędy lokalne".
