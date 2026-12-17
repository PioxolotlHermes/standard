---
status: accepted
---

# ADR 0004: R10 - the built image is scanned in CI, exceptions are owned and expire

Status: accepted (T-108, T-138; Piotrek 2026-12-02). Date: 2026-12-02. Extends ADR 0001.

## Context

ADR 0001 scans the base images named in the Dockerfile `FROM` lines. That judges the wrong artifact: what runs is the
base plus whatever the Dockerfile adds (`apk upgrade`, `pip install`, removed packages). On 2026-12-01 the nightly scan of
the running images showed CRITICAL 64 / HIGH 1668. For the five nginx/alpine images and the python images the cause was
a base tag that upstream rebuilds rarely (nginx-unprivileged `1.31.7-alpine`: last rebuild 2026-10-19, 22 fixable
CRITICAL/HIGH findings). The only possible fix is in our Dockerfile (`apk upgrade`, drop pip), but a `FROM`-line scan
cannot see it and would keep the pipeline red after the fix. The exception file also had no owner: an entry with a
reason and a date can expire without anybody being responsible for the fix.

## Decision

**R10: a repo that builds an image scans the image it builds, in CI, and fails on fixable HIGH/CRITICAL findings.**

1. The CI `build` step (kaniko, `--no-push`) also writes the image: `--destination image:ci --tar-path
   "$PWD/.security/image.tar"` (kaniko needs a `--destination` to name the tarball; nothing is pushed).
2. `security-image` (trivy, depends on `build`) runs `trivy image --input .security/image.tar --scanners vuln
   --severity HIGH,CRITICAL --ignore-unfixed` and writes `.security/trivy-1.json`; `standard security-gate` judges it
   like any other report. The push step depends on `security-gate`, the build step does not (so the gate sees the build).
3. Multi-stage Dockerfiles: the tarball is the final image, so build-only stages (node, uv) are not scanned; their
   lockfiles are covered by osv-scanner.
4. Where the runner cannot produce the image (no kaniko, image built elsewhere), fall back to the `FROM` lines of ADR 0001
   plus osv-scanner on the lockfiles, and say so in the repo's `.woodpecker.yaml`.
5. **Exceptions** stay in `security-ignore.toml` and every vulnerability entry now REQUIRES: `id`, `reason`, `task`
   (`T-NNN`, the task that owns the fix) and `expires` (ISO date; an expired entry fails the gate, so the exception
   returns to the task owner). Same model as `front/audit-allowlist.json` in home. Verified secret false positives keep
   `kind = "false-positive"` (permanent, no `task`, secrets only), as in the ADR 0001 amendment.
6. Rollout: repos bump `STANDARD_REF` and replace their `security-image`/`build` steps with the template; a repo
   without an image keeps only osv-scanner + gitleaks.

## Cost

Measured in CI (piotr-www, T-108 pilot night 2026-12-02): `build` 28 s, `security-image` 49 s (trivy DB download
included), `security-gate` 15 s. The scan still runs only when a lockfile, Dockerfile or the ignore file changes, on cron
(`nightly-full`) and on manual runs, so ordinary pushes are not slower. The trivy DB is downloaded per run (steps are
fresh containers); a persistent DB cache needs a runner volume and was not set up - the ~45 s only hit the relevant
pipelines.

## Consequences

- A fix made in the Dockerfile is visible to the gate; a base image that lags upstream no longer needs a code
  exception, just `apk upgrade` until a Renovate digest bump scans clean.
- A new fixable HIGH advisory turns the nightly cron red until the image is rebuilt or an owned, expiring exception exists.
- The scan reads the DB online (trivy-db on ghcr.io); steps have internet egress.
- Not covered: runtime config, SAST, scanning the pushed registry image (needs registry credentials in the scan step).
