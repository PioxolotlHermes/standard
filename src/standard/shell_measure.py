"""R8 for shell scripts: shellcheck from the PyPI package shellcheck-py, run through uvx (ADR 0009).

The checker stays stdlib-only: `uvx --from shellcheck-py==<catalog.toml [ci.tools] shellcheck>` fetches the pinned
binary into the uv cache (network on the first run only) and runs it with the shipped `shellcheckrc`. Findings become
one R8 violation per (file, SC code) with the count as value, like ktlint (ADR 0008), so the baseline freezes the
count. When shellcheck cannot run, one UNMEASURED `shell:R8` violation says why and the baselined shellcheck entries
are held, never stale. R3/R4 of shell stay UNMEASURED: no analyser parses bash functions (ADR 0009).
"""

import json
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path, PurePosixPath

from standard.config import Config
from standard.files import shell_scripts
from standard.model import Violation

PREFIX = "shellcheck:"
FUSE_KEY = "shell:R8"
CONFIG = "shellcheckrc"  # shipped name; synced to the repo root as `.shellcheckrc`
DEST = ".shellcheckrc"
CHUNK = 400  # files per run: keeps the command line short
TIMEOUT = 900  # seconds per run, the first one includes the package download
EXAMPLES = 3
R3_R4_HINT = "no R3/R4 analyser parses shell functions; shellcheck measures R8 only (ADR 0009)"


class ShellcheckError(Exception):
    """uvx is missing, the package could not be fetched or shellcheck failed (exit >= 2): nothing is measured."""


@dataclass(frozen=True)
class ShellResult:
    """`measured` False: the scripts were not linted, `violations` then holds the UNMEASURED fuse."""

    measured: bool = True
    violations: tuple[Violation, ...] = ()


def shellcheck_version() -> str:
    text = (resources.files("standard") / "configs" / "catalog.toml").read_text(encoding="utf-8")
    return str(tomllib.loads(text)["ci"]["tools"]["shellcheck"]["version"])


def lint_targets(root: Path, files: list[str], cfg: Config) -> list[str]:
    """Hand-written shell scripts the repo did not except from R8 as a whole."""
    globs = [e.path for e in cfg.exemptions if e.rule == "R8" and e.reason and e.path]
    return [rel for rel in shell_scripts(root, files) if not any(PurePosixPath(rel).full_match(g) for g in globs)]


def _run_chunk(command: list[str], root: Path, rels: list[str]) -> list[dict[str, object]]:
    done = subprocess.run(
        [*command, "--", *rels], cwd=root, capture_output=True, text=True, check=False, timeout=TIMEOUT
    )
    if done.returncode not in (0, 1):  # 1 = findings; 2 = unreadable file, 3/4 = bad options, else uvx failed
        raise ShellcheckError(f"shellcheck exited {done.returncode}: {done.stderr.strip()[-500:]}")
    comments = json.loads(done.stdout).get("comments")
    return [c for c in comments if isinstance(c, dict)] if isinstance(comments, list) else []


def run_shellcheck(root: Path, rels: list[str]) -> list[dict[str, object]]:
    """shellcheck's json1 comments for `rels` (repo-relative), or ShellcheckError."""
    uvx = shutil.which("uvx")
    if uvx is None:
        raise ShellcheckError("uvx is not on PATH")
    with resources.as_file(resources.files("standard") / "configs" / CONFIG) as rcfile:
        command = [uvx, "--from", f"shellcheck-py=={shellcheck_version()}", "shellcheck"]
        command += ["--rcfile", str(rcfile), "--format", "json1"]
        out: list[dict[str, object]] = []
        for start in range(0, len(rels), CHUNK):
            out += _run_chunk(command, root, rels[start : start + CHUNK])
    return out


def _line(comment: dict[str, object]) -> int:
    line = comment.get("line")
    return line if isinstance(line, int) else 0


def collect(comments: list[dict[str, object]]) -> list[Violation]:
    """json1 comments -> one R8 per (file, SC code), value = number of findings, line and text of the first."""
    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for item in comments:
        groups.setdefault((str(item.get("file", "")), f"SC{item.get('code', '')}"), []).append(item)
    found = []
    for (rel, code), items in sorted(groups.items()):
        first = min(items, key=_line)
        text = f"{len(items)} shellcheck finding(s) {code} {first.get('level', '')}, first: {first.get('message', '')}"
        found.append(Violation("R8", rel, _line(first), text, key=PREFIX + code, value=len(items)))
    return found


def _fuse(rels: list[str], reason: str) -> Violation:
    shown = ", ".join(rels[:EXAMPLES]) + (", ..." if len(rels) > EXAMPLES else "")
    msg = f"{len(rels)} shell file(s) not linted by shellcheck ({shown}): {reason} (ADR 0009)"
    return Violation("UNMEASURED", "(repo)", 0, msg, key=FUSE_KEY)


def measure_shell(root: Path, files: list[str], cfg: Config, run: bool) -> ShellResult:
    """Lint the repo's shell scripts; `run` False (`--no-shellcheck`) or a failure leaves the fuse."""
    rels = lint_targets(root, files, cfg)
    if not rels:
        return ShellResult()
    if not run:
        return ShellResult(False, (_fuse(rels, "not run (--no-shellcheck)"),))
    try:
        return ShellResult(True, tuple(collect(run_shellcheck(root, rels))))
    except (ShellcheckError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return ShellResult(False, (_fuse(rels, str(exc)),))
