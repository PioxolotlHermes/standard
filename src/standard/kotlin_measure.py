"""R3/R4 (detekt) and R8 formatting (ktlint) of Kotlin, read from the report the repo's Gradle job writes (ADR 0008).

The checker stays stdlib-only and never starts a JVM: the repo's existing Gradle CI step runs detekt with the synced
`detekt.standard.yml` and writes SARIF to `REPORT`; the standard step (after it) turns the results into ordinary
violations, so exceptions, the baseline and the diff guard treat them like the checker's own R3. Without a readable
report every Kotlin file stays UNMEASURED and the baselined Kotlin entries are held, never stale.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from standard.model import Violation

REPORT = "build/standard/detekt.sarif"
CONFIG = "detekt.standard.yml"
RULES = {"detekt.complexity.LongMethod": "R3", "detekt.complexity.CyclomaticComplexMethod": "R4"}
KTLINT = "detekt.ktlint."
NAME = re.compile(r"function (\S+)")
NUMBER = re.compile(r"too long \((\d+)\)|complexity: (\d+)")


@dataclass(frozen=True)
class KotlinResult:
    """What the detekt report measured; Kotlin files stay UNMEASURED with `hint` when `measured` is False."""

    measured: bool = False
    violations: tuple[Violation, ...] = ()
    hint: str = ""


def _size(rel: str, line: int, rule: str, text: str) -> Violation | None:
    number, name = NUMBER.search(text), NAME.search(text)
    if number is None or name is None:
        return None
    value = int(number.group(1) or number.group(2))
    return Violation(rule, rel, line, f"{text} (detekt)", key=name.group(1), value=value)


def _part(value: object, key: str) -> object:
    return value.get(key) if isinstance(value, dict) else None


def _location(result: dict[str, object]) -> tuple[str, int]:
    locations = result.get("locations")
    physical = _part(locations[0], "physicalLocation") if isinstance(locations, list) and locations else None
    line = _part(_part(physical, "region"), "startLine")
    return str(_part(_part(physical, "artifactLocation"), "uri") or ""), line if isinstance(line, int) else 0


def collect(results: list[dict[str, object]]) -> list[Violation]:
    """detekt SARIF results -> R3/R4 per function, R8 per (file, ktlint rule) with the count as value."""
    found: list[Violation] = []
    formatting: dict[tuple[str, str], list[int]] = {}
    for item in results:
        rule_id, (rel, line) = str(item.get("ruleId", "")), _location(item)
        text = str(_part(item.get("message"), "text") or "")
        if rule_id in RULES and (v := _size(rel, line, RULES[rule_id], text)):
            found.append(v)
        elif rule_id.startswith(KTLINT):
            formatting.setdefault((rel, "ktlint:" + rule_id.removeprefix(KTLINT)), []).append(line)
    for (rel, key), lines in sorted(formatting.items()):
        msg = f"{len(lines)} ktlint finding(s) {key} (first at line {lines[0]}); format the file (detekt)"
        found.append(Violation("R8", rel, lines[0], msg, key=key, value=len(lines)))
    return found


def measure_kotlin(root: Path) -> KotlinResult:
    """Read REPORT; missing or unreadable = nothing measured (the UNMEASURED fuse stays)."""
    path = root / REPORT
    if not path.is_file():
        return KotlinResult(hint=f"no {REPORT}: run the repo's Gradle detekt task first (ADR 0008)")
    try:
        runs = _part(json.loads(path.read_text(encoding="utf-8")), "runs")
    except OSError, ValueError:
        runs = None
    run = runs[0] if isinstance(runs, list) and runs else None
    results = _part(run, "results")
    if _part(_part(_part(run, "tool"), "driver"), "name") != "detekt" or not isinstance(results, list):
        return KotlinResult(hint=f"{REPORT} is not a detekt SARIF report")
    return KotlinResult(True, tuple(collect([r for r in results if isinstance(r, dict)])))
