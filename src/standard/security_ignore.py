"""`security-ignore.toml`: the reviewed list of findings the security gate may ignore (R10, ADR 0001/0004).

`[[ignore]]` with id, reason, task (T-NNN, the task that owns the fix) and expires; only a verified secret false
positive (gitleaks fingerprint) may use `kind = "false-positive"` instead of `expires` (and needs no task).
"""

import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

IGNORE_FILE = "security-ignore.toml"
FIELDS = {"id", "reason", "expires", "kind", "task"}
FALSE_POSITIVE = "false-positive"
TASK = re.compile(r"T-\d+")


@dataclass(frozen=True)
class Ignores:
    """Valid ignore ids -> reason: `timed` for any finding until its date, `permanent` for secret false positives."""

    timed: dict[str, str]
    permanent: dict[str, str]


def _timed_problem(label: str, expires: str, today: date) -> str | None:
    try:
        last_day = date.fromisoformat(expires)
    except ValueError:
        return f'{IGNORE_FILE}: entry {label} needs expires (YYYY-MM-DD) unless kind = "{FALSE_POSITIVE}"'
    if last_day < today:
        return f"{IGNORE_FILE}: {label} expired on {expires}; fix the finding or review and renew it"
    return None


def _entry_problem(entry: dict[str, Any], today: date) -> str | None:
    """What is wrong with one `[[ignore]]` entry (None = valid)."""
    ident, reason, expires, kind, task = (
        str(entry.get(k, "")).strip() for k in ("id", "reason", "expires", "kind", "task")
    )
    label = ident or "?"
    if set(entry) - FIELDS:
        return f"{IGNORE_FILE}: entry {label} has unknown fields {sorted(set(entry) - FIELDS)}"
    if not (ident and reason):
        return f"{IGNORE_FILE}: entry {label} needs id and reason"
    if kind not in ("", FALSE_POSITIVE):
        return f"{IGNORE_FILE}: {label} has unknown kind {kind!r} (only {FALSE_POSITIVE!r})"
    if kind == FALSE_POSITIVE:
        return f"{IGNORE_FILE}: {label} is permanent; remove `expires`" if expires else None
    if not TASK.fullmatch(task):
        return f'{IGNORE_FILE}: entry {label} needs task = "T-NNN" (the task that owns the fix)'
    return _timed_problem(label, expires, today)


def _entries(path: Path) -> tuple[list[dict[str, Any]], str | None]:
    """The `[[ignore]]` tables, or a problem when the file is not valid TOML of that shape."""
    try:
        entries = tomllib.loads(path.read_text(encoding="utf-8")).get("ignore", [])
    except tomllib.TOMLDecodeError as exc:
        return [], f"{IGNORE_FILE}: not valid TOML ({exc})"
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return [], f"{IGNORE_FILE}: `ignore` must be a list of [[ignore]] tables"
    return entries, None


def load_ignores(path: Path, today: date) -> tuple[Ignores, list[str]]:
    """Valid ignores and problems with the file itself (an invalid entry hides nothing)."""
    ignores = Ignores({}, {})
    if not path.is_file():
        return ignores, []
    entries, broken = _entries(path)
    problems = [broken] if broken else []
    for entry in entries:
        problem = _entry_problem(entry, today)
        if problem:
            problems.append(problem)
        else:
            (ignores.permanent if entry.get("kind") else ignores.timed)[str(entry["id"]).strip()] = str(
                entry["reason"]
            ).strip()
    return ignores, problems
