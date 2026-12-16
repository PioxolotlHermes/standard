import json
from pathlib import Path

import pytest

from tests.helpers import commit, found, git_init, lines, write_repo

PRE_T268 = "460ec416b91e9d5582ce07b13e41c721df7687bf"
ESLINT_KIT = "aeb655edfc59372753c815cff92333be794facc8"  # measures ADR 0006 and 0007
NEW = "7029827e84c47c6b6f75b08cd687a0f85f112358"
OLD_ROW = {"rule": "R2", "path": "src/pkg/a/x.py", "key": "", "value": 401}
GUARD = "R7 standard-baseline.json"


def _woodpecker(ref: str) -> str:
    return f"steps:\n  - name: standard\n    environment:\n      STANDARD_REF: {ref}\n"


def _repo(tmp_path: Path, pin: str) -> Path:
    files = {"src/pkg/a/x.py": lines(401), ".woodpecker.yaml": _woodpecker(pin)}
    root = write_repo(tmp_path, {**files, "standard-baseline.json": json.dumps([OLD_ROW])})
    git_init(root)
    return root


def _grow(root: Path, rows: list[dict[str, object]], pin: str | None) -> set[str]:
    """Commit the grown baseline (and the new pin) and run the diff guard over that commit."""
    (root / "standard-baseline.json").write_text(json.dumps([OLD_ROW, *rows]), encoding="utf-8")
    if pin:
        (root / ".woodpecker.yaml").write_text(_woodpecker(pin), encoding="utf-8")
    commit(root)
    return found(root, base="HEAD~1")


NEW_DEBT = [
    {"rule": "R8", "path": "site/a.css", "key": "stylelint:color-hex-length", "value": 3},
    {"rule": "R8", "path": "bin/run.sh", "key": "shellcheck:SC2086", "value": 2},
    {"rule": "R2", "path": "site/index.html", "key": "", "value": 700},
    {"rule": "R3", "path": "static/app.js", "key": "draw", "value": 80},
    {"rule": "UNMEASURED", "path": "(repo)", "key": "shell", "value": 1},
]


def test_pin_bump_freezes_debt_of_newly_measured_rules(tmp_path: Path) -> None:
    """Defect: a STANDARD_REF bump stays red on R7 because the new analysers' debt cannot enter the baseline."""
    root = _repo(tmp_path, PRE_T268)
    assert GUARD not in _grow(root, NEW_DEBT, NEW)


def test_same_growth_without_a_pin_bump_is_red(tmp_path: Path) -> None:
    """Defect: debt of the new languages slips into the baseline in an ordinary commit."""
    root = _repo(tmp_path, PRE_T268)
    assert GUARD in _grow(root, NEW_DEBT, None)


@pytest.mark.parametrize(
    "row",
    [
        {"rule": "R2", "path": "src/pkg/a/x.py", "key": "", "value": 450},
        {"rule": "R3", "path": "src/pkg/a/x.py", "key": "f", "value": 60},
        {"rule": "R5", "path": "src/pkg/a/x.py", "key": "", "value": 1},
    ],
)
def test_old_rule_growth_in_a_pin_bump_is_red(tmp_path: Path, row: dict[str, object]) -> None:
    """Defect: a pin bump becomes a loophole for growing the debt of rules the old pin already measured."""
    root = _repo(tmp_path, PRE_T268)
    assert GUARD in _grow(root, [row], NEW)


@pytest.mark.parametrize("pin", [ESLINT_KIT, "1" * 40])
def test_debt_the_old_pin_measured_or_an_unknown_pin_is_red(tmp_path: Path, pin: str) -> None:
    """Defect: JS R3 debt grows in a bump from a pin that already ran the ESLint kit, or from an unknown pin."""
    root = _repo(tmp_path, pin)
    assert GUARD in _grow(root, [NEW_DEBT[3]], NEW)
