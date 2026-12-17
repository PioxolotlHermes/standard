# standard

Shared code standard for the PioxolotlHermes repos: a stdlib-only checker (`standard`), shared tool configs, a library
catalog and a Woodpecker CI step template. Rules apply from the first commit; known debt is kept in a baseline that may
only shrink.

## Rules

| ID | Rule | Checked by |
|---|---|---|
| R1 | Modular monolith (production code only; tests may import any module, production must not import tests or `[tests] globs` dirs): module = top-level directory under a package root; no imports between modules. Roles in `standard.toml`: `shared`, `core` (needs an ADR), `root`, `migrations` | checker (Python AST, TS/Svelte imports) |
| R2 | Files <= 400 physical lines, tests <= 600 (override: `file_lines`, `test_file_lines`) (migrations, `# generated` files, data exempt). Applies to Python, JS/TS/Svelte and, size only (no other rule reads them), `.kt` `.kts` `.sh` `.bash` `.html` `.css` and extensionless sh/bash/dash/ksh shebang scripts (ADR 0009); Kotlin under `src/test/`, `src/androidTest/` or named `*Test.kt` is a test; `<!-- generated` and `/* generated` headers count as generated (ADR 0006). A header comment in the first 5 lines, `standard: R2 <reason>` (any comment style, reason >= 15 chars), lifts the limit up to a hard ceiling of 1000 lines; every marker is printed on each run, an added marker is an R7 violation (ADR 0003) | checker |
| R3 | Python functions <= 50 lines (override: `function_lines`) | checker (front: ESLint; other JS/TS/Svelte: the ESLint kit, ADR 0007) |
| R4 | Cyclomatic complexity <= 12 (override: `complexity`) | ruff C90 / ESLint `complexity` (via shared configs; outside `[front] dirs` the ESLint kit) |
| R5 | Code in English; Polish letters only in `[texts]` globs | checker |
| R6 | Only critical tests: each states `Defect: <what it catches>` (not empty) and contains an assertion (`assert`, `pytest.raises/warns/fail`, `self.assert*`, helper `assert_*`/`check_*`/`expect_*` except `subprocess.check_call/check_output`; JS: `expect(`, `expect.x(`, `assert(`, `assert.x(`, helpers `assertX(`/`expectX(`/`checkX(`, `toHaveScreenshot`), so it can fail. `x.test.mjs`/`.cjs` are not counted as tests yet. No limit on the amount of tests (ADR 0003) | checker |
| R7 | New suppressions (noqa, type: ignore, pyright ignore, mypy ignore-errors/disable-error-code, eslint-disable, `# shellcheck disable=` (ADR 0009), stylelint/html-validate disable comments (ADR 0010), ts-ignore/expect-error/nocheck, skip/xfail/expectedFailure/xit/xtest/todo/fixme/`test.fail`/`it.fails`, `.only`, pragma no cover, nosec, collect_ignore), a file that became `# generated` (header added or exposed; renames count as new files), an added R2 marker, new exceptions, new or grown baseline entries need Piotrek's decision (except, in a diff that changes `STANDARD_REF` in the Woodpecker config, entries of rules the old pin did not measure yet - ADR 0011); untracked files count as added. `[overrides]` and `standard.toml` globs are not guarded yet | checker with `--base` |
| R8 | Shared tooling: `ruff.standard.toml`, `eslint.standard.js`, `detekt.standard.yml` + ktlint findings (Kotlin, ADR 0008), `.shellcheckrc` + shellcheck findings per (file, SC code) (shell, ADR 0009), `htmlvalidate.standard.json` / `stylelint.standard.json` + html-validate/stylelint findings per (file, rule) (HTML/CSS, ADR 0010), mypy strict, dev tools pinned exactly (not-yet-adopted tools and floating pins can be baselined; stale synced copies cannot) | checker (drift) |
| R9 | Dependencies must be registered in `src/standard/configs/catalog.toml` with a purpose; one library per purpose (a second one needs `duplicate_of_ok = "<reason>"`) | checker |
| R10 | A repo that builds an image scans the image it builds in CI (kaniko tarball + `trivy image --input`) and fails on fixable HIGH/CRITICAL; an exception needs `id`, `reason`, `task` (T-NNN), `expires` in `security-ignore.toml` (ADR 0004) | CI template + `standard security-gate` |
| R11 | Markdown (every tracked `*.md`): structure (H1 first unless the frontmatter has `title`, one H1, no heading level jumps, blank lines around headings/fences and before lists, closed fences, no trailing whitespace except a 2-space hard break, final newline), relative links and `#anchors` resolve (GitHub slugs, Polish letters kept), frontmatter is valid YAML without duplicate keys (+ optional required keys per glob). Line length is not checked (ADR 0005) | checker; `standard fix --rule R11`; `--external` for URLs |
| UNMEASURED | Fuse against a green check over code nothing measures: one finding per language with tracked, hand-written code files whose R3/R4 no analyser covers - `kotlin`, `shell`, `js` (JS/TS/Svelte outside every `[front] dirs` entry) and languages the checker does not know (`go`, `csharp`, `powershell`, `rust`, `java`, ...). Not counted: Python, HTML/CSS, generated files, migrations, paths excepted from both R3 and R4. Baselined per language without a count ratchet (more files of a baselined language stay green, a new language is an error); a baselined language is still printed on every run (ADR 0006). `js` disappears once the ESLint kit runs (node + npm on PATH, ADR 0007). `shell` stays: no analyser parses shell functions, shellcheck covers R8 only (ADR 0009); shellcheck that could not run is a separate `shell:R8` finding; html-validate/stylelint that could not run are `html:R8`/`css:R8` (ADR 0010) | checker |

## Usage

```
uvx --from git+https://github.com/PioxolotlHermes/standard standard init      # new repo: standard.toml, baseline, configs
uvx --from git+https://github.com/PioxolotlHermes/standard standard check     # before every commit
standard check --base origin/master      # + R7 diff guard
standard check --config path/to/x.toml   # config outside the repo (read-only probing)
standard baseline [--shrink]             # write / shrink standard-baseline.json
standard sync                            # copy shared configs into the repo
standard tools --json                    # {"ruff", "format", "mypy": adopted; "eslint": JS outside [front] dirs; "html", "css"}
standard check --no-eslint               # skip the ESLint kit (plain JS stays UNMEASURED)
standard check --no-html-css             # skip html-validate/stylelint (HTML/CSS stay UNMEASURED html:R8/css:R8)
standard fix --rule R11                  # safe markdown rewrites: trailing whitespace, final newline, blank lines
standard check --external                # + R11 http(s) URLs online (nightly cron only, never per-push CI)
```

Output is one line per violation: `RULE path:line message`; exit code 1 on any error. A `.py` file that does not parse is
a `PARSE` error (R1/R3/R6 cannot check it). A baselined violation passes while it does not grow; a baseline entry that no longer fails is an error (run `standard baseline --shrink`).

CI on Woodpecker (ci.maszlanka.pl): copy the step from `templates/woodpecker-standard-step.yaml` (pin `STANDARD_REF` there) and put `templates/AGENTS-block.md` into the repo's `AGENTS.md`. The step runs
the checker and then ruff, `ruff format --check` and mypy, each only when the repo has adopted it (`standard tools --json`):
ruff = `ruff` dev dependency + `[tool.ruff] extend = "ruff.standard.toml"`; format = ruff + `[tool.standard] format = true` in
`standard.toml` (set it once the repo is formatted); mypy = `mypy` dev dependency + `[tool.mypy] strict = true` + `files` or
`packages`. A tool not adopted is R8 debt in the baseline, so adopting it is a one-line switch that the ratchet keeps.

Libraries: a dependency missing from the catalog is an R9 error. To add one, commit it to `catalog.toml` with a `purpose`. Front lint (ESLint, svelte-check, vitest) stays in the repo's
own job.

## Markdown (R11)

Checked offline on every run, one violation per file and check (the key is the check name, so the baseline ratchets
each one separately): `heading-first`, `heading-single-h1`, `heading-increment`, `blank-around-heading`,
`blank-around-fence`, `blank-before-list`, `fence-unclosed`, `trailing-whitespace`, `final-newline`, `link-file`,
`link-anchor`, `frontmatter`. Pure stdlib (no markdownlint/Node, no PyYAML): the frontmatter check flags only what YAML
rejects (`key: a: b`, a bare `-` value, unclosed quotes or `[`, tabs, a key line without a parent, duplicate keys).

- Skipped: files outside git (`.gitignore`), `node_modules/`, `.venv/`, `vendor/`, `third_party/`, `fixtures/`,
  `testdata/`, files with a `<!-- generated ... -->` / `<!-- generowane ... nie edytować -->` comment in the first 5
  lines after the frontmatter, and the globs in `[markdown] skip` of `standard.toml` (e.g. a tool-written `CHANGELOG.md`).
- Links: inline links, images and reference definitions outside code. A relative path must exist (a link leaving the
  repo is not judged); an anchor into a markdown file must match a heading slug (GitHub rules: lowercase, punctuation
  dropped, Polish letters kept, duplicates `-1`, `-2`) or an HTML `id`/`name`. An anchor that only lost its diacritics gets
  a hint with the GitHub anchor. Wikilinks `[[...]]` are not checked (ObsidianHermes has its own lint for them).
- Frontmatter schema (optional): `[[markdown.frontmatter]]` with `glob` and `required = ["title", ...]`.
- Rollout of an existing repo: `standard fix --rule R11`, review the diff, then `standard baseline` for what needs a
  human (links, headings, frontmatter); new problems fail like any other rule.

External URLs (`standard check --external [--cache FILE]`): HEAD (GET when refused) with a 10 s timeout, 8 in
parallel, redirects followed. 404/410 is an error (never baselined), other 4xx/5xx and network failures are `WARNING`
lines only; live URLs are cached for 7 days (default `~/.cache/pioxolotl-standard/links.json`). URL prefixes in
`[markdown] external_ignore` are not asked (private GitHub repos answer 404 without a login). It is flaky by nature, so
it does not run in the per-push step; run it from a nightly cron pipeline, e.g. a step with `when: [{event: cron}]` and
`uvx --python 3.15 --from "git+https://github.com/PioxolotlHermes/standard@$STANDARD_REF" standard check --external`.

## Security scans (component security testing)

Tools, one per purpose (ADR `docs/adr/0001-security-tooling.md`, registered in `catalog.toml` `[ci.tools]`): **osv-scanner**
(dependency vulnerabilities: uv.lock, requirements.txt, package-lock.json, pnpm-lock.yaml), **gitleaks** (secrets, working
tree + history), **trivy** (the image the repo builds, R10 / ADR 0004; only repos that build an image). Template:
`templates/woodpecker-security-step.yaml` (images pinned by digest). The scanners write reports to `.security/`;
`standard security-gate` fails the pipeline on HIGH/CRITICAL (CVSS >= 7; an advisory without a numeric score counts as
HIGH, as does a trivy `Severity` that is null or not LOW/MEDIUM/HIGH/CRITICAL in any case) vulnerabilities with a fix available, on known
malicious packages (`MAL-*`, fix or not, never ignorable), on any secret and on a
report that does not have its scanner's shape. Every `osv*`/`gitleaks*`/`trivy*.json` in `.security/` is judged;
`--require` (default `gitleaks`) only lists the scanners whose report must exist. The template requires all of them on
`cron`/`manual` (scans never skipped there) and only gitleaks on push/PR (dependency/image scans may be skipped). Ignore only through `security-ignore.toml` in the repo: `[[ignore]]` with `id`, `reason`, `task` (`T-NNN`, the
task that owns the fix) and `expires` (YYYY-MM-DD); without all four or past the date it fails. One exception: a verified secret false positive (test fixture, fake key,
key name, UUID reference - mostly in git history that cannot be rewritten) is ignored permanently by its gitleaks
fingerprint: `id`, mandatory `reason`, `kind = "false-positive"`, no `expires`. It hides only a secret with exactly that
fingerprint, never a vulnerability; unknown fields, an unknown kind, an empty reason or an `expires` on such an entry fail.
Vulnerability (osv/trivy) ignores always keep the expiry. Real secrets always fail. Reports go to `.security/`: it must be in
the repo's `.gitignore` (`standard sync` adds it) so a clean `git status` stays clean.

Rollout per repo: paste the template (`variables:` + steps) into `.woodpecker.yaml`, set `STANDARD_REF` of `security-gate`
to the pinned sha, add `security-gate` to `depends_on` of the image build/push steps, add `cron` to the workflow events
(push/deploy steps keep `event: [push, manual]`) and create the cron `nightly-full` (`POST /api/repos/<id>/cron`).
Python (uv.lock) and npm (package-lock.json / pnpm-lock.yaml) repos need nothing else; repos without an image drop the
`security-image` step. Scans run on lockfile/Dockerfile changes, cron and manual runs; other pushes skip them.

## ESLint variants

`standard sync` writes `eslint.standard.js` into every `[front] dirs` entry: the TypeScript/Svelte variant when its
`package.json` lists `typescript` or `typescript-eslint`, otherwise the plain-JavaScript variant
(`configs/eslint.standard.plain.js`, same rules, needs only `eslint`, `@eslint/js`, `globals`). Usage:
`import { standardConfig } from './eslint.standard.js'; export default standardConfig({ sources: ['app/**/*.js'], extra: [...] });`
`sources` are the globs where the R2/R3/R4 limits apply (default `src/**`).

JS/TS/Svelte outside every `[front] dirs` entry (repos without npm) is measured by the ESLint kit shipped in this
package (`configs/node-kit`, ADR 0007): `standard check` and `standard baseline` take `node`/`npm` from `PATH`, install
the pinned lock once per hash into `~/.cache/pioxolotl-standard/` (`npm ci --ignore-scripts`) and report its
`max-lines-per-function` / `complexity` findings as R3/R4 with the repo's limits. The CI step installs node from PyPI
(`uv tool install nodejs-wheel==<catalog [ci.tools] node>`) only when `standard tools --json` says `"eslint": true`.
Without node the files stay `UNMEASURED js` and their baselined R3/R4 debt is kept unchecked. Vendored files
(`*.min.js`): `[[exceptions]]` for R3 and R4.

Kotlin (ADR 0008): `standard sync` writes `detekt.standard.yml` (LongMethod/CyclomaticComplexMethod with the repo's
limits, ktlint) into a repo with `.kt`/`.kts`. The repo's own Gradle CI step runs detekt (`dev.detekt:detekt-cli` +
ktlint wrapper, version from `catalog.toml [ci.tools] detekt`) as a `JavaExec` task that writes
`build/standard/detekt.sarif`; `standard check` reads it: LongMethod -> R3, CyclomaticComplexMethod -> R4, ktlint -> R8
per (file, rule). Without the report Kotlin stays `UNMEASURED kotlin` and its baselined debt is kept unchecked.

Shell (ADR 0009): `.sh`/`.bash` files and extensionless scripts with a sh/bash/dash/ksh shebang. `standard sync` writes
`.shellcheckrc` into a repo with such scripts; `standard check`/`baseline` run `uvx --from shellcheck-py==<catalog
[ci.tools] shellcheck> shellcheck` with the shipped rc themselves (the uv image has `uvx`, nothing to install) and
report one R8 per (file, SC code), value = number of findings. Without `uvx` (or `--no-shellcheck`) one
`UNMEASURED shell:R8` says why and the baselined `shellcheck:` debt is kept unchecked. R3/R4 of shell stay
`UNMEASURED shell`: no analyser parses shell functions.

HTML/CSS (ADR 0010): the node kit that runs ESLint also pins html-validate and stylelint (one `npm ci`, one cache, one
node install in CI when `standard tools --json` says `eslint`, `html` or `css`). `standard sync` writes
`htmlvalidate.standard.json` (preset `html-validate:recommended`) and `stylelint.standard.json`
(`stylelint-config-standard`) into a repo with hand-written `.html`/`.css`; `standard check`/`baseline` lint with the
packaged copies only (repo configs, ignore files and disable comments do not count) and report one R8 per (file, rule),
value = number of findings. Without node (or `--no-html-css`) `UNMEASURED html:R8`/`css:R8` say why and the baselined
debt is kept unchecked. R1/R3/R4 do not apply to markup and styles: a note says so; another names HTML files with
inline `<script>` JS, which nothing lints (known gap).

## Pinning and bumping

Callers pin `STANDARD_REF: <sha>` in the `standard` step. To bump: change the sha, run
`standard sync`, commit the synced configs together with the bump. Debt of rules new in that version (e.g. R8
html-validate, R3/R4 of JS) may enter the baseline in the same commit: R7 accepts it only there and only for eras the
old pin lacked (`src/standard/pin_bump.py`, ADR 0011); growth of anything the old pin measured stays red.

## Threshold overrides (per repo)

A repo can relax or tighten R2/R3/R4 thresholds in its own `standard.toml`, but only with the owner's decision on record
(ADR `docs/adr/0002-threshold-overrides.md`):

```toml
[overrides.R3]
function_lines = 60
reason = "parsers with long match tables, ..."
adr = "docs/adr/0004-function-size.md"   # must exist in the repo; the owner's decision is documented there
```

| Rule | Keys (positive integers) | Default |
|---|---|---|
| R2 | `file_lines`, `test_file_lines` | 400, 600 |
| R3 | `function_lines` | 50 |
| R4 | `complexity` | 12 |

`reason` and `adr` are mandatory per rule table; an unknown rule or key, a missing/empty `reason`/`adr`, a non-numeric or
non-positive value is a config error (exit 2), a missing ADR file is a `CONFIG` error. `standard check` prints every active
override (`override R3 function_lines=60 (docs/adr/0004-...)`). R4 (ruff C90) and
the ESLint limits are enforced by the synced configs, so `standard sync` writes the effective values into
`ruff.standard.toml` / `eslint.standard*.js` (the drift check expects exactly those); run it after adding an override.
`[overrides.R6] test_code_ratio` and the baseline entry `R6 budget` were removed (ADR 0003): they are ignored with a
`WARNING`, delete them. Prefer an R2 header marker to an R2 override for a single file that cannot be split.

## Exceptions policy

Over a limit = split the code. Never raise a threshold, never add an exception, an R2 marker or an `[overrides]` entry on
your own: `[[exceptions]]` (path, rule, reason, all three required, otherwise a CONFIG error that suppresses nothing;
`CONFIG` and `PARSE` errors cannot be excepted;
with `adr = "<existing ADR file>"` R7 treats it as decided), an R2 header
marker (`# standard: R2 <reason>`, preferred over an R2 exception for a file that cannot be split, up to 1000 lines),
`[overrides]` (with an ADR) and every new suppression need Piotrek's decision (`tasks ask`). Default thresholds change only here, in this repo.

## Znane błędy lokalne

Brak (sprawdzone 2026-12-17: `uv run pytest` lokalnie 302 passed, 0 failed, 0 skipped, ok. 6 min; test zestawu
ESLint potrzebuje `node` i `npm` na PATH, jak w kroku `tests` w CI). Komenda `zamknij` maszynowni dopuszcza przy
zamknięciu zmiany tylko błędy wymienione tutaj, każdy inny czerwony test ją zatrzymuje.
