"""Paths where the checker used to report success without having checked anything."""

import json
from pathlib import Path

import pytest

from standard.cli import main
from tests.helpers import CONFIG, commit, found, git_init, lines, write_repo

BIG = {"src/pkg/a/x.py": lines(401), "src/pkg/b/y.py": lines(450)}


def test_exception_without_path_or_rule_silences_nothing(tmp_path: Path) -> None:
    """Defect: an `[[exceptions]]` entry missing `path` (a typo) silences the whole rule in the repo (S9 P1-3)."""
    for entry in ('rule = "R2"\nreason = "big tables here"\n', 'path = "**"\nreason = "big tables here"\n'):
        root = write_repo(tmp_path / str(len(entry)), BIG, CONFIG + "\n[[exceptions]]\n" + entry)
        assert found(root) >= {"CONFIG standard.toml", "R2 src/pkg/a/x.py", "R2 src/pkg/b/y.py"}, entry


@pytest.mark.parametrize("rule", ["CONFIG", "PARSE"])
def test_exception_cannot_silence_config_or_parse_errors(tmp_path: Path, rule: str) -> None:
    """Defect: `[[exceptions]]` with rule CONFIG/PARSE and path `**` hides a missing core ADR or an unparsable file."""
    entry = f'\n[[exceptions]]\nrule = "{rule}"\npath = "**"\nreason = "silence the whole repo"\n'
    config = CONFIG.replace("0001-core.md", "missing.md") + entry
    root = write_repo(tmp_path, {"src/pkg/a/x.py": "def (:\n"}, config)
    assert found(root) >= {"CONFIG standard.toml", "PARSE src/pkg/a/x.py"}


def test_check_exits_non_zero_on_errors(tmp_path: Path) -> None:
    """Defect: `standard check` prints errors but exits 0, so every CI step stays green."""
    root = write_repo(tmp_path, BIG)
    assert main(["check", "--root", str(root)]) == 1
    (root / "src/pkg/a/x.py").write_text("x = 1\n", encoding="utf-8")
    (root / "src/pkg/b/y.py").write_text("y = 1\n", encoding="utf-8")
    assert main(["check", "--root", str(root)]) == 0


def test_failing_git_diff_is_an_error(tmp_path: Path) -> None:
    """Defect: an unknown diff base (bad ref, shallow clone) makes R7 report no violations instead of failing."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": "x = 1\n"})
    git_init(root)
    assert "R7 (diff)" in found(root, base="no-such-ref")


def test_new_baseline_entry_is_red(tmp_path: Path) -> None:
    """Defect: a new key in the baseline (new debt, not grown debt) passes the diff guard."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": lines(401), "standard-baseline.json": "[]"})
    (root / "standard-baseline.json").write_text(
        json.dumps([{"rule": "R2", "path": "src/pkg/a/x.py", "key": "", "value": 401}]), encoding="utf-8"
    )
    git_init(root)
    (root / "src/pkg/b/y.py").parent.mkdir(parents=True)
    (root / "src/pkg/b/y.py").write_text(lines(402), encoding="utf-8")
    assert main(["baseline", "--root", str(root)]) == 0
    assert "R7 standard-baseline.json" in found(root, base="HEAD")


def test_baseline_created_after_adoption_is_red(tmp_path: Path) -> None:
    """Defect: deleting the baseline in one commit and regenerating it later hides all new debt from R7."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": "x = 1\n"})
    git_init(root)
    (root / "src/pkg/a/x.py").write_text(lines(401), encoding="utf-8")
    assert main(["baseline", "--root", str(root)]) == 0
    assert "R7 standard-baseline.json" in found(root, base="HEAD")


def test_python_syntax_error_is_reported(tmp_path: Path) -> None:
    """Defect: a .py file that does not parse skips R1/R3/R6 for that file without a word."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": "def broken(:\n    pass\n"})
    assert found(root) == {"PARSE src/pkg/a/x.py"}


@pytest.mark.parametrize("suffix", [".jsx", ".mts", ".cts"])
def test_less_common_js_suffixes_are_code(tmp_path: Path, suffix: str) -> None:
    """Defect: a .jsx/.mts/.cts file of any size, in Polish, without Defect: passes every rule."""
    test = "test('a', () => {\n  run();\n});\n"
    files = {f"web/big{suffix}": lines(401, "const za" + chr(0x17C) + " = 1;"), f"web/x.test{suffix}": test}
    assert {f"R2 web/big{suffix}", f"R5 web/big{suffix}", f"R6 web/x.test{suffix}"} <= found(
        write_repo(tmp_path, files)
    )


def test_diff_guard_works_when_root_is_a_subdirectory(tmp_path: Path) -> None:
    """Defect: `--root` below the git toplevel makes `git show base:<path>` miss, so new exceptions pass R7."""
    write_repo(tmp_path / "svc", {"src/pkg/a/x.py": lines(401)})
    (tmp_path / "README.md").write_text("# mono\n", encoding="utf-8")
    git_init(tmp_path)
    exception = '\n[[exceptions]]\npath = "src/pkg/a/x.py"\nrule = "R2"\nreason = "vendored table"\n'
    (tmp_path / "svc/standard.toml").write_text(CONFIG + exception, encoding="utf-8")
    commit(tmp_path)
    assert "R7 standard.toml" in found(tmp_path / "svc", base="HEAD~1")
