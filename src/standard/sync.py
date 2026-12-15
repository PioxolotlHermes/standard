"""Shipped configs and `standard sync`."""

import json
from importlib import resources
from pathlib import Path, PurePosixPath

from standard.config import Config, ConfigError
from standard.files import is_hand_written, shell_scripts
from standard.overrides import Limits

TYPESCRIPT_PACKAGES = ("typescript", "typescript-eslint")
# file suffix -> shipped config the checker lints with (from the package, the synced copy is for editors, ADR 0010)
WEB_CONFIGS = {".html": "htmlvalidate.standard.json", ".css": "stylelint.standard.json"}


def shipped_text(name: str) -> str:
    return (resources.files("standard") / "configs" / name).read_text(encoding="utf-8")


def rendered_text(name: str, limits: Limits) -> str:
    """Shipped config with the repo's effective R2/R3/R4 limits (ruff/ESLint/detekt apply them, not the checker)."""
    text = shipped_text(name)
    ceiling = max(limits.marked_lines, limits.code_lines, limits.test_lines)  # ESLint R2 = ceiling only (ADR 0003)
    swaps = [("max-complexity = 12", f"max-complexity = {limits.complexity}")]
    if name in ("shellcheckrc", *WEB_CONFIGS.values()):
        swaps = []  # shellcheck, html-validate and stylelint have no size or complexity limits (ADR 0009, 0010)
    if name == "detekt.standard.yml":
        swaps = [
            ("allowedLines: 50", f"allowedLines: {limits.function_lines}"),
            ("allowedComplexity: 12", f"allowedComplexity: {limits.complexity}"),
        ]
    if name.startswith("eslint"):
        swaps = [
            ("complexity: ['error', 12]", f"complexity: ['error', {limits.complexity}]"),
            ("max-lines': ['error', { max: 1000,", f"max-lines': ['error', {{ max: {ceiling},"),
            (
                "max-lines-per-function': ['error', { max: 50,",
                f"max-lines-per-function': ['error', {{ max: {limits.function_lines},",
            ),
        ]
    for old, new in swaps:
        if old not in text:
            raise ValueError(f"{name}: shipped config no longer contains {old!r}; update rendered_text")
        text = text.replace(old, new)
    return text


def eslint_variant(root: Path, front: str) -> str:
    """Shipped ESLint config for a front dir: the TypeScript one when package.json lists typescript, else plain JS."""
    try:
        data = json.loads((root / front / "package.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return "eslint.standard.js"
    names = {name for key in ("dependencies", "devDependencies") for name in data.get(key, {})}
    return "eslint.standard.js" if names & set(TYPESCRIPT_PACKAGES) else "eslint.standard.plain.js"


def targets(root: Path, files: list[str], cfg: Config) -> dict[str, str]:
    """Repo-relative destination -> shipped file name."""
    out = {}
    for rel in files:
        path = PurePosixPath(rel)
        if path.name == "pyproject.toml":
            out[str(path.with_name("ruff.standard.toml"))] = "ruff.standard.toml"
    for front in cfg.front_dirs:
        out[f"{front}/eslint.standard.js"] = eslint_variant(root, front)
    if any(rel.endswith((".kt", ".kts")) for rel in files):
        out["detekt.standard.yml"] = "detekt.standard.yml"  # the repo's Gradle job runs detekt with it (ADR 0008)
    if shell_scripts(root, files):
        out[".shellcheckrc"] = "shellcheckrc"  # what the checker lints with, and an editor's shellcheck too (ADR 0009)
    for suffix, name in WEB_CONFIGS.items():
        if any(rel.endswith(suffix) and is_hand_written(root, rel) for rel in files):
            out[name] = name  # drift R8 keeps the copy equal to what the checker lints with (ADR 0010)
    return out


def ensure_gitignore(root: Path) -> bool:
    """Add `.security/` (scanner reports) to .gitignore so a clean `git status` stays clean; True when changed."""
    path = root / ".gitignore"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if any(line.strip().rstrip("/").lstrip("/") == ".security" for line in text.splitlines()):
        return False
    path.write_text(text + ("" if not text or text.endswith("\n") else "\n") + ".security/\n", encoding="utf-8")
    return True


def sync(root: Path, files: list[str], cfg: Config) -> list[str]:
    """Copy the shipped configs into the repo; returns the paths that changed."""
    changed = []
    for rel, name in sorted(targets(root, files, cfg).items()):
        dest, text = root / rel, rendered_text(name, cfg.limits)
        if dest.is_symlink() or not dest.resolve().is_relative_to(root.resolve()):
            raise ConfigError(f"{rel} is a symlink or leads outside the repo; sync writes only regular files inside it")
        if not dest.is_file() or dest.read_text(encoding="utf-8") != text:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
            changed.append(rel)
    if ensure_gitignore(root):
        changed.append(".gitignore")
    return changed
