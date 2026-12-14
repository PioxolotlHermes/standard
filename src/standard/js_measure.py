"""R3/R4 of JS/TS/Svelte outside [front] dirs, measured by the shipped ESLint kit (ADR 0007).

ESLint's JSON results become ordinary violations, so exceptions, the baseline and the diff guard treat them like the
checker's own R3. The baseline key is the function name from ESLint's message; unnamed functions share one
`(anonymous)` entry per file and rule, ratcheted by the maximum.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from standard.config import Config
from standard.eslint_ci import node_tools, run_eslint
from standard.model import Violation
from standard.unmeasured import plain_js

RULES = {"max-lines-per-function": "R3", "complexity": "R4"}
NAME = re.compile(r"'([^']*)'")
NUMBER = re.compile(r"\((\d+)\)|complexity of (\d+)")
ANONYMOUS = "(anonymous)"


@dataclass(frozen=True)
class JsResult:
    """What one ESLint run measured; files missing from `measured` stay UNMEASURED with `hint` as the reason."""

    measured: frozenset[str] = frozenset()
    violations: tuple[Violation, ...] = ()
    hint: str = ""
    unparsed: tuple[str, ...] = field(default=())


def _violation(rel: str, message: dict[str, object]) -> Violation | None:
    rule = RULES.get(str(message.get("ruleId")))
    text = str(message.get("message", ""))
    number = NUMBER.search(text)
    if rule is None or number is None:
        return None
    name = NAME.search(text)
    value = int(number.group(1) or number.group(2))
    line = message.get("line")
    return Violation(
        rule,
        rel,
        line if isinstance(line, int) else 0,
        f"{text} (ESLint)",
        key=name.group(1) if name else ANONYMOUS,
        value=value,
    )


def _relative(root: Path, file_path: object) -> str:
    path = Path(str(file_path))
    return path.resolve().relative_to(root.resolve()).as_posix() if path.is_absolute() else path.as_posix()


def collect(root: Path, results: list[dict[str, object]]) -> JsResult:
    """Violations and measured files from ESLint's JSON; a fatal (parse) error leaves the file unmeasured."""
    measured, unparsed, found = set(), [], []
    for item in results:
        rel = _relative(root, item.get("filePath"))
        raw = item.get("messages")
        messages = [m for m in raw if isinstance(m, dict)] if isinstance(raw, list) else []
        if any(m.get("fatal") for m in messages):
            unparsed.append(rel)
            continue
        measured.add(rel)
        found += [v for m in messages if (v := _violation(rel, m))]
    hint = f"ESLint could not parse {', '.join(unparsed[:3])}" if unparsed else ""
    return JsResult(frozenset(measured), tuple(found), hint, tuple(unparsed))


def measure_js(root: Path, files: list[str], cfg: Config) -> JsResult:
    """Run the kit on the repo's JS outside [front] dirs; without node/npm nothing is measured (the fuse stays)."""
    rels = plain_js(root, files, cfg)
    if not rels:
        return JsResult()
    if node_tools() is None:
        return JsResult(hint="node/npm not on PATH, ESLint did not run (CI: nodejs-wheel package, ADR 0007)")
    return collect(root, run_eslint(root, rels, cfg.limits))
