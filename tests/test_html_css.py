"""HTML/CSS under html-validate + stylelint from the shared node kit (R8), R1/R3/R4 not applicable (ADR 0010)."""

import json
import shutil
from pathlib import Path

import pytest

from standard.cli import main
from standard.engine import Tools, run_check
from standard.sync import shipped_text
from standard.web_measure import collect
from tests.helpers import git_init, write_repo

CONFIGS = {name: shipped_text(name) for name in ("htmlvalidate.standard.json", "stylelint.standard.json")}
PAGE = '<!DOCTYPE html>\n<html lang="en">\n<head><title>t</title></head>\n<body><p>x</div></body>\n</html>\n'
EMPTY_RULES = "a {}\nb {}\n"
CSS_OFF = "/* style" + "lint-disable */\n"  # concatenated so this file does not carry the directive itself
HTML_OFF = "<!-- [html-validate" + "-disable close-order] -->\n"


def errors(root: Path, run: bool = True) -> set[str]:
    return {f"{v.rule} {v.path} {v.key}" for v in run_check(root, tools=Tools(html_css=run)).errors}


def test_findings_group_per_file_and_rule() -> None:
    """Defect: a lint finding is lost, or keyed by line so the baseline churns on every edit."""
    items: list[dict[str, object]] = [
        {"file": "a.css", "rule": "block-no-empty", "line": 9, "message": "Empty block"},
        {"file": "a.css", "rule": "block-no-empty", "line": 2, "message": "Empty block"},
        {"file": "b.css", "rule": "CssSyntaxError", "line": 1, "message": "Unclosed block"},
    ]
    found = {(v.rule, v.path, v.key, v.value, v.line) for v in collect("css", items)}
    assert found == {
        ("R8", "a.css", "stylelint:block-no-empty", 2, 2),
        ("R8", "b.css", "stylelint:CssSyntaxError", 1, 1),
    }


def test_linters_run_with_the_shipped_configs_and_the_ratchet_bites(tmp_path: Path) -> None:
    """Defect: HTML/CSS read green unlinted, a repo config or disable comment silences them, or debt grows (npm)."""
    assert shutil.which("node") and shutil.which("npm"), "node and npm must be on PATH (CI: uv tool nodejs-wheel)"
    local = {".stylelintrc.json": '{"rules": {"block-no-empty": null}}', ".htmlvalidate.json": '{"rules": {}}'}
    files = {"site/a.html": HTML_OFF + PAGE, "site/a.css": CSS_OFF + EMPTY_RULES, **local, **CONFIGS}
    root = write_repo(tmp_path, files)
    assert {"R8 site/a.html html-validate:close-order", "R8 site/a.css stylelint:block-no-empty"} <= errors(root)
    assert main(["baseline", "--no-eslint", "--no-shellcheck", "--root", str(root)]) == 0
    assert errors(root) == set()
    (root / "site/a.css").write_text(EMPTY_RULES + "i {}\n", encoding="utf-8")
    assert errors(root) == {"R8 site/a.css stylelint:block-no-empty"}  # 3 findings, the baseline froze 2


def test_without_node_the_fuse_says_why_and_the_debt_is_held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Defect: without node HTML/CSS read as linted, or the baselined lint debt turns stale and gets dropped."""
    entry = {"rule": "R8", "path": "a.css", "key": "stylelint:block-no-empty", "value": 2}
    files = {"a.css": EMPTY_RULES, "a.html": PAGE, "standard-baseline.json": json.dumps([entry]), **CONFIGS}
    root = write_repo(tmp_path, files)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    report = run_check(root, tools=Tools(html_css=True))
    fuses = {v.key: v.message for v in report.errors if v.rule == "UNMEASURED"}
    assert set(fuses) == {"html:R8", "css:R8"} and "node and npm are not on PATH" in fuses["css:R8"]
    assert not [v for v in report.errors if v.rule == "BASELINE"]
    assert main(["baseline", "--shrink", "--no-eslint", "--no-html-css", "--root", str(root)]) == 0
    assert entry in json.loads((root / "standard-baseline.json").read_text(encoding="utf-8"))


def test_scope_and_inline_script_gap_are_reported(tmp_path: Path) -> None:
    """Defect: R1/R3/R4 silently look measured for HTML/CSS, or inline <script> JS passes as linted (ADR 0010 gap)."""
    page = PAGE.replace("<body>", "<body><script>let x = 1;</script>")
    data = '<script type="application/ld+json">{}</script>\n<script src="app.js"></script>\n'
    root = write_repo(tmp_path, {"a.html": page, "b.html": data, "c.css": "a { color: red; }\n", **CONFIGS})
    notes = run_check(root, tools=Tools()).notes
    assert any("R1/R3/R4 not applicable" in note for note in notes)
    assert [note for note in notes if "inline <script>" in note] == [
        "1 HTML file(s) with inline <script> (a.html): that JS is not linted, R3/R4/R8 (ADR 0010 gap)"
    ]


def test_sync_ships_the_configs_and_an_edited_copy_is_r8(tmp_path: Path) -> None:
    """Defect: a repo with HTML/CSS gets no lint config, or relaxes its copy (rules off) unnoticed."""
    root = write_repo(tmp_path, {"a.html": PAGE, "a.css": "a { color: red; }\n"})
    assert main(["sync", "--root", str(root)]) == 0
    for name, text in CONFIGS.items():
        assert (root / name).read_text(encoding="utf-8") == text
    (root / "stylelint.standard.json").write_text('{"rules": {}}\n', encoding="utf-8")
    assert "R8 stylelint.standard.json " in errors(root, run=False)


@pytest.mark.parametrize(("rel", "line"), [("a.css", CSS_OFF), ("a.html", HTML_OFF)])
def test_added_lint_directive_needs_a_decision(tmp_path: Path, rel: str, line: str) -> None:
    """Defect: a new in-file stylelint/html-validate suppression passes the diff guard (R7)."""
    root = write_repo(tmp_path, {rel: "x\n", **CONFIGS})
    git_init(root)
    (root / rel).write_text(line + "x\n", encoding="utf-8")
    assert f"R7 {rel}" in {f"{v.rule} {v.path}" for v in run_check(root, base="HEAD").errors}
