from pathlib import Path

import pytest

from standard.cli import main
from tests.helpers import CONFIG, found, lines, write_repo


@pytest.mark.parametrize(
    ("path", "text", "bad"),
    [
        ("src/pkg/a/x.py", lines(400), False),
        ("src/pkg/a/x.py", lines(401), True),
        ("tests/test_x.py", lines(600), False),
        ("tests/test_x.py", lines(601), True),
        ("front/src/lib/a/x.test.ts", lines(601, "const x = 1;"), True),
        ("src/pkg/migrations/versions/0001_x.py", lines(900), False),
        ("src/pkg/a/gen.py", "# generated\n" + lines(900), False),
        ("src/pkg/a/data.json", lines(1500, "{}"), False),
    ],
)
def test_file_size_limits(tmp_path: Path, path: str, text: str, bad: bool) -> None:
    """Defect: oversized files slip through, or exempt files (migrations, generated, data) are flagged."""
    errors = found(write_repo(tmp_path, {path: text, "src/pkg/a/code.py": lines(1)}))
    assert (f"R2 {path}" in errors) is bad


@pytest.mark.parametrize(("body_lines", "decorator", "bad"), [(49, "", False), (50, "", True), (49, "@dec\n", False)])
def test_function_length(tmp_path: Path, body_lines: int, decorator: str, bad: bool) -> None:
    """Defect: a 51-line function passes, or decorators are counted towards the 50-line limit."""
    text = f"{decorator}def f() -> None:\n" + lines(body_lines, "    x = 1")
    errors = found(write_repo(tmp_path, {"src/pkg/a/x.py": text}))
    assert ("R3 src/pkg/a/x.py" in errors) is bad


def test_polish_letters_only_in_declared_texts(tmp_path: Path) -> None:
    """Defect: Polish identifiers/comments spread through the code; UI text files must stay allowed."""
    text = f"x = '{chr(0x105)}'\n"
    config = CONFIG + '\n[texts]\nglobs = ["src/pkg/i18n/pl*.py"]\n'
    files = {"src/pkg/a/x.py": text, "src/pkg/i18n/pl.py": text, "README.md": text}
    errors = found(write_repo(tmp_path, files, config))
    assert {e for e in errors if e.startswith("R5")} == {"R5 src/pkg/a/x.py"}


MARK = "standard" + ": R2 "  # concatenated so this file does not carry the marker itself
REASON = "generated lookup table, no logic to split"


@pytest.mark.parametrize(
    ("path", "header", "size", "bad"),
    [
        ("src/pkg/a/x.py", f"# {MARK}{REASON}\n", 900, False),
        ("src/pkg/a/x.ts", f"// {MARK}{REASON}\n", 900, False),
        ("src/pkg/a/x.ts", f"/* {MARK}{REASON} */\n", 900, False),
        ("src/pkg/a/x.svelte", f"<!-- {MARK}{REASON} -->\n", 900, False),
        ("src/pkg/a/x.py", f"# {MARK}{REASON}\n", 1001, True),  # the ceiling holds even with a marker
        ("src/pkg/a/x.py", f"# {MARK}short\n", 900, True),  # reason below 15 characters
        ("src/pkg/a/x.py", f"# {MARK}\n", 100, True),  # marker without a reason, file within the limit
        ("src/pkg/a/x.py", f"\n\n\n\n\n# {MARK}{REASON}\n", 900, True),  # beyond the first 5 lines: not a marker
    ],
)
def test_r2_marker_lifts_the_limit_up_to_the_ceiling(
    tmp_path: Path, path: str, header: str, size: int, bad: bool
) -> None:
    """Defect: the marker is ignored, accepted without a reason, honoured past the ceiling or deep in the file."""
    root = write_repo(tmp_path, {path: header + lines(size)})
    assert (f"R2 {path}" in found(root)) is bad


def test_r2_markers_are_listed_on_every_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Defect: a marked file hides its justification, so the exceptions cannot be reviewed from the CI log."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": f"# {MARK}{REASON}\n" + lines(900)})
    assert main(["check", "--root", str(root)]) == 0
    assert f"R2 marker src/pkg/a/x.py:1 {REASON}" in capsys.readouterr().out
