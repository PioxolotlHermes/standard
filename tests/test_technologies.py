"""R2 for Kotlin/shell/HTML/CSS and the UNMEASURED fuse (ADR 0006)."""

import json
from pathlib import Path

import pytest

from standard.cli import main
from standard.engine import run_check
from standard.sync import shipped_text
from tests.helpers import CONFIG, found, git_init, lines, write_repo

MARK = "standard" + ": R2 "  # concatenated so this file does not carry the marker itself
FRONT = CONFIG + '\n[front]\ndirs = ["web"]\n'
POLISH = "Za" + chr(0x17C) + chr(0xF3) + chr(0x142) + "w\n"  # escapes keep this test file ASCII (R5)


@pytest.mark.parametrize(
    ("path", "size", "bad"),
    [
        ("app/src/main/kotlin/A.kt", 401, True),
        ("build.gradle.kts", 401, True),
        ("bin/deploy.sh", 401, True),
        ("bin/run.bash", 401, True),
        ("site/index.html", 401, True),
        ("site/style.css", 401, True),
        ("site/index.html", 400, False),
        ("app/src/test/kotlin/ATest.kt", 600, False),  # a Kotlin test source set has the test limit
        ("app/src/androidTest/kotlin/UiCheck.kt", 500, False),
        ("app/src/main/kotlin/ParserTest.kt", 500, False),
    ],
)
def test_r2_covers_kotlin_shell_html_css(tmp_path: Path, path: str, size: int, bad: bool) -> None:
    """Defect: an oversized file in a language the checker did not load passes R2 silently."""
    assert (f"R2 {path}" in found(write_repo(tmp_path, {path: lines(size, "x")}))) is bad


@pytest.mark.parametrize("header", ["<!-- generated -->", "/* generated */"])
def test_generated_html_and_css_are_exempt(tmp_path: Path, header: str) -> None:
    """Defect: a generated page or stylesheet is held to the hand-written size limit."""
    assert found(write_repo(tmp_path, {"site/out.html": header + "\n" + lines(900, "x")})) == set()


def test_size_only_files_get_no_other_rule(tmp_path: Path) -> None:
    """Defect: Polish page text or shell code is run through R5/R6/R1, so every family page goes red."""
    files = {"site/index.html": POLISH, "site/style.css": "/* " + POLISH, "tests/test_x.sh": POLISH}
    # shell/HTML/CSS: not linted here (run_check default) and no R3/R4 analyser for shell, plus the missing synced
    # .shellcheckrc and HTML/CSS lint configs
    synced = {"R8 .shellcheckrc", "R8 htmlvalidate.standard.json", "R8 stylelint.standard.json"}
    assert found(write_repo(tmp_path, files)) == {"UNMEASURED (repo)"} | synced


def test_marker_in_shell_and_html_lifts_r2(tmp_path: Path) -> None:
    """Defect: a justified `standard: R2` header is ignored in shell or HTML files."""
    reason = "single deploy script kept whole on purpose"
    files = {"bin/x.sh": f"#!/bin/sh\n# {MARK}{reason}\n" + lines(900, "x"), "s/a.html": f"<!-- {MARK}{reason} -->\n"}
    assert not {e for e in found(write_repo(tmp_path, files)) if e.startswith("R2")}


def unmeasured(root: Path) -> dict[str, str]:
    return {v.key: v.message for v in run_check(root).errors if v.rule == "UNMEASURED"}


def test_kotlin_and_shell_are_unmeasured(tmp_path: Path) -> None:
    """Defect: Kotlin or shell code without any R3/R4 analyser is reported green."""
    files = {"app/A.kt": "x\n", "app/B.kt": "x\n", "bin/x.sh": "x\n", "src/pkg/a/x.py": "x = 1\n"}
    found_langs = unmeasured(write_repo(tmp_path, files))
    assert set(found_langs) == {"kotlin", "shell", "shell:R8"}  # shell:R8 = shellcheck not run (ADR 0009)
    assert "2 " in found_langs["kotlin"] and "app/A.kt" in found_langs["kotlin"]


def test_html_css_python_are_not_unmeasured(tmp_path: Path) -> None:
    """Defect: languages that are measured (or where R3/R4 do not apply) raise a false R3/R4 UNMEASURED."""
    files = {"s/a.html": "x\n", "s/a.css": "x\n", "src/pkg/a/x.py": "x = 1\n", "gen.sh": "# generated\nx\n"}
    assert set(unmeasured(write_repo(tmp_path, files))) == {"html:R8", "css:R8"}  # only: linters not run (ADR 0010)


def test_js_measured_only_under_an_eslint_front_dir(tmp_path: Path) -> None:
    """Defect: JS outside the ESLint front dir counts as measured, or JS inside it as unmeasured."""
    files = {"web/eslint.standard.js": "x\n", "web/src/a.ts": "x\n", "web/src/b.svelte": "x\n"}
    assert unmeasured(write_repo(tmp_path / "in", files, FRONT)) == {}
    out = unmeasured(write_repo(tmp_path / "out", {**files, "scripts/tool.mjs": "x\n"}, FRONT))
    assert set(out) == {"js"} and "scripts/tool.mjs" in out["js"]


def test_shipped_eslint_configs_are_not_unmeasured_js(tmp_path: Path) -> None:
    """Defect: the standard's own ESLint config (the R3/R4 analyser, R8-checked copy) counts as unmeasured code."""
    files = {"src/pkg/configs/eslint.standard.js": "x\n", "src/pkg/configs/eslint.standard.plain.js": "x\n"}
    assert unmeasured(write_repo(tmp_path, files)) == {}


def test_unknown_languages_are_unmeasured(tmp_path: Path) -> None:
    """Defect: a language the checker does not know at all (Go, C#, PowerShell) is invisible."""
    files = {"tool/main.go": "x\n", "tool/A.cs": "x\n", "tool/x.ps1": "x\n", "tool/y.psm1": "x\n"}
    assert set(unmeasured(write_repo(tmp_path, files))) == {"go", "csharp", "powershell"}


def test_exceptions_for_r3_and_r4_exclude_files(tmp_path: Path) -> None:
    """Defect: a path the repo excepted from R3 and R4 (e.g. dane/**) still raises UNMEASURED."""
    rules = "".join(
        f'\n[[exceptions]]\npath = "dane/**"\nrule = "{r}"\nreason = "scratch data"\n' for r in ("R3", "R4")
    )
    root = write_repo(tmp_path, {"dane/x.sh": "x\n", "dane/y.kt": "x\n"}, CONFIG + rules)
    assert set(unmeasured(root)) == {"shell:R8"}  # R8 is not excepted, so shellcheck still has to lint it


def test_baselined_language_stays_green_as_files_grow(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Defect: one more script in a baselined language blocks work, a new language passes, or debt is silent."""
    root = write_repo(tmp_path, {"bin/a.sh": "x\n", ".shellcheckrc": shipped_text("shellcheckrc")})
    assert main(["baseline", "--no-shellcheck", "--root", str(root)]) == 0
    (root / "bin/b.sh").write_text("x\n", encoding="utf-8")
    assert found(root) == set()
    assert main(["check", "--no-shellcheck", "--root", str(root)]) == 0
    assert "UNMEASURED shell" in capsys.readouterr().out
    (root / "app.kt").write_text("x\n", encoding="utf-8")
    assert found(root) == {"UNMEASURED (repo)", "R8 detekt.standard.yml"}  # Kotlin also needs the synced detekt config


def test_shrink_drops_a_language_that_became_measured(tmp_path: Path) -> None:
    """Defect: `baseline --shrink` keeps an UNMEASURED entry after the last file of that language is gone."""
    root = write_repo(tmp_path, {"bin/a.sh": "x\n", "src/pkg/a/x.py": "x = 1\n"})
    assert main(["baseline", "--no-shellcheck", "--root", str(root)]) == 0
    (root / "bin/a.sh").unlink()
    assert main(["baseline", "--shrink", "--no-shellcheck", "--root", str(root)]) == 0
    assert json.loads((root / "standard-baseline.json").read_text()) == []


@pytest.mark.parametrize(("rel", "line"), [("bin/x.sh", "# " + MARK), ("s/a.html", "<!-- " + MARK)])
def test_added_r2_marker_in_size_only_file_is_red(tmp_path: Path, rel: str, line: str) -> None:
    """Defect: an R2 marker added to a shell script or HTML page skips the owner's decision (R7)."""
    root = write_repo(tmp_path, {"src/pkg/a/keep.py": "x = 1\n"})
    git_init(root)
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(f"{line}long enough reason here\nx\n", encoding="utf-8")
    assert f"R7 {rel}" in found(root, base="HEAD")
