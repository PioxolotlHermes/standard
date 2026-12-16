"""R7: new rule suppressions, new exceptions and baseline growth need a decision (tasks ask)."""

import json
import re
import subprocess
import tomllib
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from standard.baseline import BASELINE_FILE
from standard.files import GIT, SIZED_EXT, is_generated_header, is_shell_script
from standard.model import Violation
from standard.pin_bump import WOODPECKER, frozen_by_bump, old_pin

# Character classes keep these patterns from matching their own source line.
MARKERS = {
    "noq[a]": re.compile(r"\bnoq[a]\b"),
    "type: ignor[e]": re.compile(r"type:\s*ignor[e]"),
    "eslint-disabl[e]": re.compile(r"eslint-disabl[e]"),
    "ts-ignor[e]": re.compile(r"ts-ignor[e]"),
    "@ts-expect-erro[r]": re.compile(r"@ts-expect-erro[r]"),
    "pytest.mark.ski[p]": re.compile(r"pytest\.mark\.ski[p]"),
    ".ski[p](": re.compile(r"\.ski[p]\("),
    ".onl[y](": re.compile(r"\.onl[y]\("),
    "standard: R[2] marker": re.compile(
        r"(?:#|//|/\*|<!--)\s*standard:\s*R[2]\b"
    ),  # a file-size justification is an exception (ADR 0003)
    "pytest.mark.xfai[l]": re.compile(r"pytest\.mark\.xfai[l]"),
    "mypy: ignore-error[s]": re.compile(r"#\s*mypy:\s*ignore-error[s]"),
    "pragma: no cove[r]": re.compile(r"pragma:\s*no\s*cove[r]"),
    "nose[c]": re.compile(r"#\s*nose[c]\b"),
    "collect_ignor[e]": re.compile(r"\bcollect_ignor[e]"),
    "@ts-nochec[k]": re.compile(r"@ts-nochec[k]"),
    "xi[t]( / xtes[t]( / xdescrib[e](": re.compile(r"\bx(?:i[t]|tes[t]|describ[e])\("),
    "test.fai[l]( / it.fail[s](": re.compile(r"\b(?:it|test)\.fai(?:[l]|l[s])\("),
    "pyright: ignor[e]": re.compile(r"pyright:\s*ignor[e]"),
    "mypy: disable-error-cod[e]": re.compile(r"#\s*mypy:\s*disable-error-cod[e]"),
    "expectedFailur[e]": re.compile(r"\bexpectedFailur[e]\b"),
    ".tod[o]( / .fixm[e](": re.compile(r"\.(?:tod[o]|fixm[e])\("),
    ".ski[p].each / .ski[p]If( / .onl[y].each": re.compile(r"\.(?:ski[p]|onl[y])(?:\.each|If\()"),
    "shellcheck disabl[e]": re.compile(r"#\s*shellcheck\s.*\bdisabl[e]\s*="),  # ADR 0009
    # the checker ignores both (ADR 0010), editors and repo-run linters do not
    "stylelint-disabl[e]": re.compile(r"stylelint-disabl[e]"),
    "html-validate-disabl[e]": re.compile(r"\[html-validate-disabl[e]"),
}
GENERATED_HEADER = "generated header in line 1 (switches off R2/R3/R5/R6)"
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DECISION = "needs Piotrek's decision (tasks ask)"


class DiffError(Exception):
    """git could not produce the diff."""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([GIT, "-C", str(root), *args], check=False, capture_output=True, text=True, errors="replace")


def _new_path(header: str) -> str:
    """Path from a `+++ b/<path>` header; git appends a tab after names with spaces and quotes unusual ones."""
    name = header[4:].rstrip("\t")
    if name.startswith('"') and name.endswith('"'):
        name = name[1:-1]
    return name[2:] if name.startswith("b/") else ""


def _parse_diff(text: str) -> Iterator[tuple[str, int, str]]:
    """Added lines of a `-U0` diff; hunk lengths decide what is content, so a `++ ` line is not a header."""
    path, number, old_left, new_left = "", 0, 0, 0
    for line in text.splitlines():
        if old_left or new_left:
            if line.startswith("+"):
                yield path, number, line[1:]
                number, new_left = number + 1, new_left - 1
            elif line.startswith("-"):
                old_left -= 1
            continue
        hunk = HUNK.match(line)
        if hunk:
            old_left, number, new_left = int(hunk.group(1) or 1), int(hunk.group(2)), int(hunk.group(3) or 1)
        elif line.startswith("+++ "):
            path = _new_path(line)
        elif line.startswith("diff "):
            path = ""


def _sized(root: Path, rel: str) -> bool:
    """A file the size rule reads: a SIZED_EXT suffix or a shell script found by its shebang (ADR 0009)."""
    return PurePosixPath(rel).suffix in SIZED_EXT or is_shell_script(root, rel)


def _untracked_code(root: Path) -> list[str]:
    """Code files git does not track yet (the local check before `git add`)."""
    listing = _git(root, "ls-files", "-z", "--others", "--exclude-standard")
    return [rel for rel in filter(None, listing.stdout.split("\0")) if (root / rel).is_file() and _sized(root, rel)]


def _untracked(root: Path) -> Iterator[tuple[str, int, str]]:
    """Every line of untracked code files."""
    for rel in _untracked_code(root):
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        yield from ((rel, number, line) for number, line in enumerate(text.splitlines(), 1))


def _diff(root: Path, base: str, *options: str, paths: tuple[str, ...] = ()) -> str:
    """`git diff base` against the working tree; renames off (a renamed file shows all its lines) and fixed `a/` `b/`
    prefixes whatever `diff.noprefix`/`diff.mnemonicPrefix` the user configured."""
    fixed = ("--no-color", "--no-ext-diff", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", "--relative")
    proc = _git(root, "-c", "core.quotepath=off", "diff", *fixed, *options, base, "--", *paths)
    if proc.returncode != 0:
        raise DiffError(f"git diff against {base} failed: {proc.stderr.strip()}")
    return proc.stdout


def added_lines(root: Path, base: str) -> Iterator[tuple[str, int, str]]:
    """(path, line number, text) for every line added since `base` (working tree and untracked files included)."""
    yield from _parse_diff(_diff(root, base, "-U0"))
    yield from _untracked(root)


def _line_violations(path: str, number: int, text: str) -> list[Violation]:
    found = [label for label, pattern in MARKERS.items() if pattern.search(text)]
    return [Violation("R7", path, number, f"added `{label}`: {DECISION}", baselinable=False) for label in found]


def _marker_violations(root: Path, base: str) -> list[Violation]:
    out = []
    for path, number, text in added_lines(root, base):
        if _sized(root, path):
            out += _line_violations(path, number, text)
    return out


def _is_generated(text: str | None) -> bool:
    first = (text or "").splitlines()[:1]
    return bool(first) and is_generated_header(first[0])


def _generated_violations(root: Path, base: str) -> list[Violation]:
    """A code file generated now but not at `base`, whether its first line was added or exposed by a deletion."""
    changed = filter(None, _diff(root, base, "--name-only", "-z").split("\0"))
    out = []
    for rel in sorted({*changed, *_untracked_code(root)}):
        path = root / rel
        if not path.is_file() or not _sized(root, rel):
            continue
        now = path.read_text(encoding="utf-8", errors="replace")
        if _is_generated(now) and not _is_generated(_show(root, base, rel)):
            out.append(Violation("R7", rel, 1, f"added `{GENERATED_HEADER}`: {DECISION}", baselinable=False))
    return out


def _show(root: Path, base: str, rel: str) -> str | None:
    """`rel` at `base`; `./` resolves it from `root`, which may be below the git toplevel."""
    proc = _git(root, "show", f"{base}:./{rel}")
    return proc.stdout if proc.returncode == 0 else None


def _exception_keys(text: str) -> set[tuple[str, str]]:
    items = tomllib.loads(text).get("exceptions", [])
    return {(str(i.get("path")), str(i.get("rule"))) for i in items}


def _undecided_keys(root: Path, text: str) -> set[tuple[str, str]]:
    """Exceptions without an `adr` file in the repo - an ADR holds the owner's decision, as for overrides."""
    items = tomllib.loads(text).get("exceptions", [])
    decided = {
        (str(i.get("path")), str(i.get("rule"))) for i in items if i.get("adr") and (root / str(i["adr"])).is_file()
    }
    return _exception_keys(text) - decided


def _exception_violations(root: Path, base: str, config_rel: str) -> list[Violation]:
    old, new = _show(root, base, config_rel), root / config_rel
    if old is None or not new.is_file():
        return []  # adoption commit: nothing to compare against
    added = _undecided_keys(root, new.read_text(encoding="utf-8")) - _exception_keys(old)
    return [Violation("R7", config_rel, 0, f"new exception {r} {p}: {DECISION}", baselinable=False) for p, r in added]


def _baseline_rows(text: str) -> dict[tuple[str, str, str], int]:
    return {(e["rule"], e["path"], e["key"]): int(e["value"]) for e in json.loads(text)}


def _bumped_from(root: Path, base: str) -> str | None:
    """The old STANDARD_REF when this diff bumps the pin in the Woodpecker config (ADR 0011)."""
    try:
        return old_pin(_diff(root, base, "-U0", paths=WOODPECKER))
    except DiffError:
        return None


def _baseline_violations(root: Path, base: str, config_rel: str | None) -> list[Violation]:
    old, new = _show(root, base, BASELINE_FILE), root / BASELINE_FILE
    if old is None and config_rel and _show(root, base, config_rel) is not None:
        old = "[]"  # adopted at base without a baseline file: any entry now is new debt
    if old is None or not new.is_file():
        return []
    before = _baseline_rows(old)
    grown = [k for k, v in _baseline_rows(new.read_text(encoding="utf-8")).items() if v > before.get(k, 0)]
    if grown:
        pin = _bumped_from(root, base)
        grown = [k for k in grown if not frozen_by_bump(k, pin)]
    return [
        Violation("R7", BASELINE_FILE, 0, f"baseline grew for {r} {p}: {DECISION}", baselinable=False)
        for r, p, _ in grown
    ]


def check_diff(root: Path, base: str, config_rel: str | None) -> list[Violation]:
    try:
        out = _marker_violations(root, base) + _generated_violations(root, base)
    except DiffError as exc:
        return [Violation("R7", "(diff)", 0, str(exc), baselinable=False)]
    if config_rel:
        out += _exception_violations(root, base, config_rel)
    return out + _baseline_violations(root, base, config_rel)
