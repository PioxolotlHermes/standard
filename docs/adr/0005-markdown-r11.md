---
status: accepted
---

# ADR 0005: R11 - markdown structure, links and frontmatter are checked in every repo

Status: accepted in principle (Piotrek, T-226 quality review: variant 1a "rule R11 in `standard` -> CI of every repo");
details proposed by CORI on 2026-12-05 (night run, no review yet). Date: 2026-12-05.

## Context

Piotrek (T-226): "no markdownlint and formatting, no check of plain links and anchors (lychee etc.), no frontmatter
validation, nothing for .md outside wiedza/". Markdown is most of the documentation in every repo (READMEs, ADRs,
runbooks, skills with YAML frontmatter). Measured on 2026-12-05 over 14 clones (695 checked markdown files): 38 broken
relative links, 10 anchors that GitHub does not resolve (mostly written without Polish letters: `#stacki-na-hoscie-hub`
for the heading "Stacki na hoście hub"), 1 hand-written frontmatter YAML rejects (`description: ... v2.2: ...` in a
skill; another 166 in the generated task export, which R11 skips) and about 3800 structure problems, nearly all blank
lines around headings/fences/lists.

Risk it protects against: documentation that silently stops working (a link or anchor into a moved or renamed file, a
skill or note whose frontmatter tools cannot parse). Measured by: the R11 `link-file`, `link-anchor` and `frontmatter`
counts per repo, which may only shrink (baseline).

## Decision

1. **R11** in the checker, offline, on every `standard check` (so in the per-push CI step), over every tracked `*.md`:
   structure (H1 first unless the frontmatter has `title`, one H1, no heading level jumps, blank lines around headings
   and fences and before lists, closed fences, no trailing whitespace except a two-space hard break, final newline),
   relative links and `#anchors` (GitHub slug rules, Polish letters kept), frontmatter that YAML accepts without
   duplicate keys plus optional required keys per glob (`[[markdown.frontmatter]]`). Line length is not checked
   (Polish prose).
2. **Number R11**, not R10: R10 is the image scan (ADR 0004).
3. **Stdlib only**, like the rest of the checker (runtime dependencies: none): no markdownlint (Node), no pymarkdownlnt,
   no PyYAML. The frontmatter check is a conservative YAML subset that flags only what YAML rejects; on 2026-12-05 it
   agreed with PyYAML (plus a duplicate-key loader) on all 259 frontmatters of the 14 clones: 167 rejected, 92
   accepted, no false positive or negative.
4. **One violation per (file, check)** with the count as the value (summed in the baseline, like R5), so the existing
   baseline ratchets each check separately and the output stays one line per file and check.
5. **`standard fix --rule R11`** rewrites only what cannot change the rendered meaning: trailing whitespace, the final
   newline, blank lines around headings/fences/lists. On the 14 clones it removes every structure finding and is
   idempotent; links, headings and frontmatter stay manual.
6. **External URLs** only with `standard check --external` (HEAD/GET, timeout, 7-day cache of live URLs, 404/410 =
   error, everything else a warning), meant for a nightly cron, never the per-push step (network = flaky).
7. Skipped: vendored/fixture/generated files (`<!-- generated ... -->`, the Polish `generowane ... nie edytować` marker of
   the task export), gitignored files, and `[markdown] skip` globs. Wikilinks `[[...]]` are left to ObsidianHermes'
   own lint.

## Cost

Runtime on the largest repo (InfraAutomation, 332 markdown files): about 1 s including interpreter start. Rollout per repo: one `standard fix
--rule R11` commit (mostly blank lines) and a baseline for the manual remainder. A new markdown file must follow the
rules from its first commit.

## Consequences

- Moving or renaming a document fails CI until the links into it are fixed.
- Generated markdown without a marker is linted; such a repo adds the marker or a `[markdown] skip` glob.
- Not covered: spelling, line length, wikilinks, links inside HTML attributes.
