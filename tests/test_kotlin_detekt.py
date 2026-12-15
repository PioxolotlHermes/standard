"""Kotlin R3/R4 + ktlint from the detekt SARIF report the repo's Gradle job writes (ADR 0008)."""

import json
from dataclasses import replace
from pathlib import Path

from standard.engine import run_check
from standard.kotlin_measure import REPORT
from standard.overrides import Limits
from standard.sync import rendered_text
from tests.helpers import write_repo

KT = "app/src/main/kotlin/pl/x/ui/Screen.kt"
LONG = "The function Screen is too long (61). The maximum length is 50."
COMPLEX = (
    "The function asText appears to be too complex based on Cyclomatic Complexity (complexity: 16). "
    "The maximum allowed complexity for methods is set to '12'"
)


def _result(rule: str, text: str, line: int = 3) -> dict[str, object]:
    region = {"startLine": line}
    location = {"physicalLocation": {"artifactLocation": {"uri": KT}, "region": region}}
    return {"ruleId": rule, "message": {"text": text}, "locations": [location]}


def _repo(root: Path, results: list[dict[str, object]] | None, tool: str = "detekt") -> Path:
    files = {KT: "package pl.x.ui\n", "detekt.standard.yml": rendered_text("detekt.standard.yml", Limits())}
    if results is not None:
        files[REPORT] = json.dumps({"runs": [{"tool": {"driver": {"name": tool}}, "results": results}]})
    return write_repo(root, files)


def _errors(root: Path) -> set[str]:
    return {f"{v.rule} {v.path} {v.key}" for v in run_check(root).errors}


def test_detekt_findings_become_r3_r4_r8_violations(tmp_path: Path) -> None:
    """Defect: a too long / too complex Kotlin function or unformatted file passes because the report is ignored."""
    results = [
        _result("detekt.complexity.LongMethod", LONG),
        _result("detekt.complexity.CyclomaticComplexMethod", COMPLEX),
        _result("detekt.ktlint.ImportOrdering", "Imports must be ordered"),
        _result("detekt.ktlint.ImportOrdering", "Imports must be ordered", 9),
    ]
    errors = _errors(_repo(tmp_path, results))
    assert errors == {f"R3 {KT} Screen", f"R4 {KT} asText", f"R8 {KT} ktlint:ImportOrdering"}


def test_baselined_debt_holds_but_growth_fails(tmp_path: Path) -> None:
    """Defect: the baseline lets a Kotlin function grow past its frozen size (the ratchet does not bite)."""
    root = _repo(tmp_path, [_result("detekt.complexity.LongMethod", LONG.replace("61", "70"))])
    entry = {"rule": "R3", "path": KT, "key": "Screen", "value": 61}
    (root / "standard-baseline.json").write_text(json.dumps([entry]), encoding="utf-8")
    assert _errors(root) == {f"R3 {KT} Screen"}
    (root / REPORT).unlink()
    errors = _errors(root)
    assert errors == {"UNMEASURED (repo) kotlin"}  # no report: debt held, not stale, but Kotlin is unmeasured


def test_missing_or_foreign_report_leaves_kotlin_unmeasured(tmp_path: Path) -> None:
    """Defect: Kotlin reads as measured (green) when detekt never ran or the file is another tool's SARIF."""
    assert "UNMEASURED (repo) kotlin" in _errors(_repo(tmp_path / "none", None))
    assert "UNMEASURED (repo) kotlin" in _errors(_repo(tmp_path / "other", [], tool="ktlint"))
    assert "UNMEASURED (repo) kotlin" not in _errors(_repo(tmp_path / "clean", []))


def test_detekt_config_carries_the_repo_limits() -> None:
    """Defect: detekt measures with the shipped 50/12 while the repo's decided override says otherwise."""
    text = rendered_text("detekt.standard.yml", replace(Limits(), function_lines=40, complexity=9))
    assert "allowedLines: 40" in text and "allowedComplexity: 9" in text
