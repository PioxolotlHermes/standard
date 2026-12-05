"""`standard sync` / `init`: write only what they own, and never render a config that silently drops an override."""

import json
from pathlib import Path

import pytest

from standard import sync as sync_module
from standard.cli import main
from standard.config import ConfigError, parse_config
from standard.init_repo import init_repo
from standard.sync import rendered_text
from tests.helpers import CONFIG, write_repo

ADR = "docs/adr/0003-x.md"
OK = f'reason = "owner decision"\nadr = "{ADR}"\n'
OVERRIDES = f"[overrides.R2]\nfile_lines = 1200\n{OK}\n[overrides.R3]\nfunction_lines = 60\n{OK}"


@pytest.mark.parametrize("name", ["eslint.standard.js", "eslint.standard.plain.js"])
def test_every_size_override_reaches_eslint(name: str) -> None:
    """Defect: `function_lines`/`file_lines` overrides are accepted but ESLint keeps enforcing the defaults."""
    text = rendered_text(name, parse_config(CONFIG + OVERRIDES).limits)
    assert "'max-lines-per-function': ['error', { max: 60," in text
    assert "'max-lines': ['error', { max: 1200," in text


def test_shipped_config_drift_fails_rendering(monkeypatch: pytest.MonkeyPatch) -> None:
    """Defect: a reformatted shipped config no longer contains the swapped text and overrides vanish silently."""
    reformatted = rendered_text("eslint.standard.js", parse_config(CONFIG).limits).replace("{ max: 50,", "{max: 50,")
    monkeypatch.setattr(sync_module, "shipped_text", lambda name: reformatted)
    with pytest.raises(ValueError, match="max-lines-per-function"):
        rendered_text("eslint.standard.js", parse_config(CONFIG).limits)


def test_sync_does_not_write_through_a_symlink(tmp_path: Path) -> None:
    """Defect: a managed config that is a symlink makes `sync` overwrite a file outside the repo."""
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me\n", encoding="utf-8")
    root = write_repo(tmp_path / "repo", {"pyproject.toml": '[project]\nname = "x"\n'})
    (root / "ruff.standard.toml").symlink_to(outside)
    assert main(["sync", "--root", str(root)]) == 2
    assert outside.read_text(encoding="utf-8") == "keep me\n"


def test_sync_does_not_write_through_a_symlinked_directory(tmp_path: Path) -> None:
    """Defect: a front dir that is a symlink (`front -> ../outside`) makes `sync` write a config outside the repo."""
    (tmp_path / "outside").mkdir()
    root = write_repo(tmp_path / "repo", {}, CONFIG + '\n[front]\ndirs = ["front"]\n')
    (root / "front").symlink_to(tmp_path / "outside")
    assert main(["sync", "--root", str(root)]) == 2
    assert list((tmp_path / "outside").iterdir()) == []


def test_init_keeps_an_existing_baseline(tmp_path: Path) -> None:
    """Defect: `init` in a repo that lost standard.toml wipes its recorded baseline debt."""
    debt = [{"rule": "R2", "path": "src/a.py", "key": "", "value": 450}]
    (tmp_path / "standard-baseline.json").write_text(json.dumps(debt), encoding="utf-8")
    with pytest.raises(ConfigError):
        init_repo(tmp_path, [], [])
    assert json.loads((tmp_path / "standard-baseline.json").read_text(encoding="utf-8")) == debt
    assert not (tmp_path / "standard.toml").exists()
