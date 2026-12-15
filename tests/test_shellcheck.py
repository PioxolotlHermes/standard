"""Shell scripts under shellcheck (R8) through uvx, R3/R4 of shell honestly UNMEASURED (ADR 0009)."""

import json
import shutil
from pathlib import Path

import pytest

from standard.cli import main
from standard.engine import Tools, run_check
from standard.shell_measure import collect
from standard.sync import shipped_text
from tests.helpers import commit, git_init, write_repo

RC = {".shellcheckrc": shipped_text("shellcheckrc")}
UNQUOTED = "#!/bin/bash\necho $1\nls $HOME\n"
DIRECTIVE = "# shell" + "check disable=SC2086\n"  # concatenated so this file does not carry the directive itself


def errors(root: Path, shellcheck: bool = True) -> set[str]:
    return {f"{v.rule} {v.path} {v.key}" for v in run_check(root, tools=Tools(shellcheck=shellcheck)).errors}


def test_findings_group_per_file_and_code(tmp_path: Path) -> None:
    """Defect: a shellcheck finding is lost, or keyed by line so the baseline churns on every edit."""
    comments: list[dict[str, object]] = [
        {"file": "bin/a.sh", "line": 7, "code": 2086, "level": "info", "message": "Double quote"},
        {"file": "bin/a.sh", "line": 3, "code": 2086, "level": "info", "message": "Double quote"},
        {"file": "deploy", "line": 1, "code": 2148, "level": "error", "message": "Add a shebang"},
    ]
    found = {(v.rule, v.path, v.key, v.value, v.line) for v in collect(comments)}
    assert found == {("R8", "bin/a.sh", "shellcheck:SC2086", 2, 3), ("R8", "deploy", "shellcheck:SC2148", 1, 1)}


@pytest.mark.parametrize(
    ("name", "text", "shell"),
    [
        ("bin/deploy", "#!/bin/bash\nx\n", True),
        ("bin/run", "#!/usr/bin/env -S bash -e\nx\n", True),
        ("bin/boot", "#!/bin/sh\nx\n", True),
        ("bin/zshrc", "#!/bin/zsh\nx\n", False),  # shellcheck does not know zsh
        ("bin/tool", "#!/usr/bin/env python3\nx\n", False),
        ("bin/notes", "x\n", False),
    ],
)
def test_extensionless_scripts_are_found_by_shebang(tmp_path: Path, name: str, text: str, shell: bool) -> None:
    """Defect: a deploy script without `.sh` escapes R2, the fuse and shellcheck, or a python tool counts as shell."""
    root = write_repo(tmp_path, {name: text + "x\n" * 401})
    found = errors(root, shellcheck=False)
    expected = {f"R2 {name} ", "UNMEASURED (repo) shell", "UNMEASURED (repo) shell:R8", "R8 .shellcheckrc "}
    assert (found == expected) if shell else not found


def test_shellcheck_runs_with_the_shipped_rc_and_the_ratchet_bites(tmp_path: Path) -> None:
    """Defect: shell is reported green without being linted, a nested rc silences it, or the debt can grow (uvx)."""
    assert shutil.which("uvx"), "uvx must be on PATH (CI: the uv image)"
    nested = {"bin/.shellcheckrc": "disable=all\n"}  # only the synced root copy counts
    root = write_repo(tmp_path, {"bin/a.sh": UNQUOTED, "bin/deploy": UNQUOTED, **RC, **nested})
    found = errors(root)
    assert {"R8 bin/a.sh shellcheck:SC2086", "R8 bin/deploy shellcheck:SC2086"} <= found
    assert not {e for e in found if "shell:R8" in e}
    assert main(["baseline", "--no-eslint", "--root", str(root)]) == 0
    assert errors(root) == set()
    (root / "bin/a.sh").write_text(UNQUOTED + "cat $2\n", encoding="utf-8")
    assert errors(root) == {"R8 bin/a.sh shellcheck:SC2086"}  # 3 findings, the baseline froze 2


def test_without_uvx_the_fuse_says_why_and_the_debt_is_held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Defect: without uvx shell reads as linted, or the baselined shellcheck debt turns stale and gets dropped."""
    entry = {"rule": "R8", "path": "bin/a.sh", "key": "shellcheck:SC2086", "value": 2}
    root = write_repo(tmp_path, {"bin/a.sh": UNQUOTED, "standard-baseline.json": json.dumps([entry]), **RC})
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    report = run_check(root, tools=Tools(shellcheck=True))
    fuses = [v for v in report.errors if v.key == "shell:R8"]
    assert len(fuses) == 1 and "uvx is not on PATH" in fuses[0].message
    assert not [v for v in report.errors if v.rule == "BASELINE"]
    assert main(["baseline", "--shrink", "--no-eslint", "--root", str(root)]) == 0
    assert entry in json.loads((root / "standard-baseline.json").read_text(encoding="utf-8"))


def test_sync_ships_the_rc_and_an_edited_copy_is_r8(tmp_path: Path) -> None:
    """Defect: a repo with shell scripts gets no .shellcheckrc, or edits it (e.g. disable=...) unnoticed."""
    root = write_repo(tmp_path, {"bin/deploy": "#!/bin/sh\necho ok\n"})
    assert main(["sync", "--root", str(root)]) == 0
    assert (root / ".shellcheckrc").read_text(encoding="utf-8") == RC[".shellcheckrc"]
    (root / ".shellcheckrc").write_text(RC[".shellcheckrc"] + "disable=SC2086\n", encoding="utf-8")
    assert "R8 .shellcheckrc " in errors(root, shellcheck=False)


@pytest.mark.parametrize("rel", ["bin/a.sh", "bin/deploy"])
def test_added_shellcheck_directive_needs_a_decision(tmp_path: Path, rel: str) -> None:
    """Defect: a new in-file shellcheck suppression (also in a script without `.sh`) passes the diff guard (R7)."""
    root = write_repo(tmp_path, {rel: "#!/bin/bash\necho ok\n", **RC})
    git_init(root)
    (root / rel).write_text("#!/bin/bash\n" + DIRECTIVE + "echo $1\n", encoding="utf-8")
    assert f"R7 {rel}" in {f"{v.rule} {v.path}" for v in run_check(root, base="HEAD").errors}
    commit(root)
    assert not [v for v in run_check(root, base="HEAD").errors if v.rule == "R7"]
