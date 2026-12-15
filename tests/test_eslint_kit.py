"""ESLint kit for JS/TS/Svelte outside [front] dirs (ADR 0007)."""

import json
import re
import shutil
import tomllib
from pathlib import Path

import pytest

from standard.cli import main
from standard.engine import Tools, run_check
from standard.js_measure import collect
from standard.sync import shipped_text
from tests.helpers import found, write_repo

ROOT = Path(__file__).resolve().parents[1]
LONG = "export function long() {\n  let a = 1;\n" + "  a += 1;\n" * 60 + "  return a;\n}\n"
BRANCHY = (
    "export function branchy(x) {\n"
    + "".join(f"  if (x === {i}) return {i};\n" for i in range(14))
    + "  return 0;\n}\n"
)
SVELTE = '<script lang="ts">\n  let count: number = 0;\n</script>\n<button on:click={() => count++}>{count}</button>\n'


def kit(name: str) -> str:
    return (ROOT / "src/standard/configs/eslint-ci" / name).read_text(encoding="utf-8")


def test_eslint_results_become_violations_and_parse_errors_stay_unmeasured(tmp_path: Path) -> None:
    """Defect: an ESLint finding is lost or keyed unstably (baseline churn), or an unparsed file counts as measured."""
    results: list[dict[str, object]] = [
        {
            "filePath": str(tmp_path / "web/a.js"),
            "messages": [
                {"ruleId": "max-lines-per-function", "line": 3, "message": "Function 'load' has too many lines (73)."},
                {"ruleId": "complexity", "line": 9, "message": "Arrow function has a complexity of 15. Maximum is 12."},
            ],
        },
        {"filePath": str(tmp_path / "web/b.js"), "messages": [{"fatal": True, "line": 1, "message": "Parsing error"}]},
    ]
    result = collect(tmp_path, results)
    assert {(v.rule, v.path, v.key, v.value) for v in result.violations} == {
        ("R3", "web/a.js", "load", 73),
        ("R4", "web/a.js", "(anonymous)", 15),
    }
    assert result.measured == {"web/a.js"}
    assert result.unparsed == ("web/b.js",)


def test_without_node_the_fuse_stays_and_says_why(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Defect: with no node on PATH plain JS silently counts as measured, or the error does not say what is missing."""
    root = write_repo(tmp_path, {"web/a.js": LONG})
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    unmeasured = [v for v in run_check(root, tools=Tools(eslint=True)).errors if v.rule == "UNMEASURED"]
    assert len(unmeasured) == 1
    assert "node/npm not on PATH" in unmeasured[0].message


def test_kit_measures_plain_js_ts_and_svelte(tmp_path: Path) -> None:
    """Defect: plain JS/TS/Svelte stays unmeasured in CI, or the kit misses a long or branchy function (needs npm)."""
    assert shutil.which("node") and shutil.which("npm"), "node and npm must be on PATH (CI: uv tool nodejs-wheel)"
    files = {"web/a.js": LONG, "web/b.ts": BRANCHY.replace("(x)", "(x: number)"), "web/c.svelte": SVELTE}
    root = write_repo(tmp_path, files)
    assert {f"{v.rule} {v.path} {v.key}" for v in run_check(root, tools=Tools(eslint=True)).errors} == {
        "R3 web/a.js long",
        "R4 web/b.ts branchy",
    }
    assert main(["baseline", "--root", str(root)]) == 0
    assert run_check(root, tools=Tools(eslint=True)).errors == []
    # without the kit the fuse is back, but the recorded JS debt is kept, neither stale nor dropped by --shrink
    assert found(root) == {"UNMEASURED (repo)"}
    assert main(["baseline", "--shrink", "--no-eslint", "--root", str(root)]) == 0
    assert run_check(root, tools=Tools(eslint=True)).errors == []


def test_kit_pins_match_the_catalog_and_the_ci_template() -> None:
    """Defect: the kit, catalog [ci.tools] and the CI step pin different ESLint/node versions (the register lies)."""
    tools = tomllib.loads(shipped_text("catalog.toml"))["ci"]["tools"]
    pins = json.loads(kit("package.json"))["devDependencies"]
    lock = json.loads(kit("package-lock.json"))["packages"]
    assert all(lock[f"node_modules/{name}"]["version"] == version for name, version in pins.items())
    assert tools["eslint"]["version"] == pins["eslint"]
    template = (ROOT / "templates/woodpecker-standard-step.yaml").read_text(encoding="utf-8")
    own_ci = (ROOT / ".woodpecker.yaml").read_text(encoding="utf-8")
    for text in (template, own_ci):
        assert re.findall(r"nodejs-wheel==([\d.]+)", text) == [tools["node"]["version"]]
