"""Discovering and classifying the files of a checked repo."""

import ast
import itertools
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

JS_EXT = frozenset({".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"})
CODE_EXT = frozenset({".py", ".svelte"}) | JS_EXT
# R2 (file size) only: no other rule reads these (HTML pages carry Polish text, shell has no R1 modules), ADR 0006
SIZE_ONLY_EXT = frozenset({".kt", ".kts", ".sh", ".bash", ".html", ".css"})
SIZED_EXT = CODE_EXT | SIZE_ONLY_EXT
KOTLIN_TEST_SETS = frozenset({"test", "androidTest"})  # Gradle source sets: src/test/..., src/androidTest/...
# `x.test.mjs`/`.cjs` (node:test) are not counted as tests yet: that turns existing repos red (decision pending)
TEST_JS_EXT = JS_EXT - {".mjs", ".cjs"}
SKIP_DIRS = frozenset(
    {".git", "node_modules", ".venv", "venv", "__pycache__", ".svelte-kit", "build", "dist", ".mypy_cache"}
    | {".ruff_cache", ".pytest_cache", "test-results", "playwright-report", ".tox"}
)
GENERATED = ("# generated", "// generated", "<!-- generated", "/* generated")
MARKER = re.compile(r"(?:#|//|/\*|<!--)\s*standard:\s*R2\b(.*)$")
MARKER_SCAN = 5
SHELL_EXT = (".sh", ".bash")
# `#!/bin/sh`, `#!/usr/bin/env bash`, `#!/usr/bin/env -S bash -e`: the shells shellcheck knows (no zsh), ADR 0009
SHEBANG = re.compile(rb"#!\s*\S*/(?:env\s+(?:-\S+\s+)*)?(?:sh|bash|dash|ksh)\b")
GIT = shutil.which("git") or "git"


@dataclass(frozen=True)
class Source:
    rel: str
    text: str
    lines: tuple[str, ...]
    is_test: bool
    counted: bool  # hand-written: not generated and not an Alembic migration version
    marker: tuple[int, str] | None = None  # (line, reason) of a `standard: R2 <reason>` header comment

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.rel).suffix


def find_marker(lines: tuple[str, ...]) -> tuple[int, str] | None:
    """The R2 marker in the first MARKER_SCAN lines: (1-based line, reason without comment closers)."""
    for number, line in enumerate(lines[:MARKER_SCAN], 1):
        match = MARKER.search(line)
        if match:
            return number, match.group(1).replace("*/", "").replace("-->", "").strip(" \t:-—")
    return None


def is_generated_header(line: str) -> bool:
    """Line 1 is exactly a generated marker (`<!-- generated -->` and `/* generated */` closers allowed)."""
    return line.strip().removesuffix("-->").removesuffix("*/").strip() in GENERATED


def _is_kotlin_test(path: PurePosixPath) -> bool:
    in_test_set = any(a == "src" and b in KOTLIN_TEST_SETS for a, b in itertools.pairwise(path.parts[:-1]))
    return path.suffix in {".kt", ".kts"} and (in_test_set or path.stem.endswith("Test"))


def is_test_path(rel: str) -> bool:
    path = PurePosixPath(rel)
    name = path.name
    if "tests" in path.parts[:-1] or any(part.startswith("e2e") for part in path.parts[:-1]):
        return True
    if any(name.endswith(f"{kind}{ext}") for kind in (".test", ".spec") for ext in TEST_JS_EXT):
        return True
    return (name.startswith("test_") and name.endswith(".py")) or _is_kotlin_test(path)


def _matches(rel: str, globs: tuple[str, ...]) -> bool:
    return any(PurePosixPath(rel).full_match(g) for g in globs)


def is_migration(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    return any(a == "migrations" and b == "versions" for a, b in itertools.pairwise(parts))


def _git_files(root: Path) -> list[str] | None:
    cmd = [GIT, "-C", str(root), "rev-parse", "--show-toplevel"]
    top = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root.resolve():
        return None
    listing = subprocess.run(
        [GIT, "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [name for name in listing.stdout.split("\0") if name]


def _walk_files(root: Path) -> list[str]:
    found: list[str] = []
    for current, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        found += [(Path(current) / n).relative_to(root).as_posix() for n in names]
    return found


def list_files(root: Path) -> list[str]:
    """Repo-relative posix paths of regular files (git view when root is a repo, else a directory walk)."""
    names = _git_files(root)
    if names is None:
        names = _walk_files(root)
    kept = [n for n in names if not SKIP_DIRS.intersection(PurePosixPath(n).parts[:-1])]
    kept = [n for n in kept if (root / n).is_file() and not (root / n).is_symlink()]
    return sorted(kept)


def is_shell_script(root: Path, rel: str) -> bool:
    """A `.sh`/`.bash` file, or a file without an extension whose shebang names sh/bash/dash/ksh."""
    path = PurePosixPath(rel)
    if path.suffix or path.name.startswith("."):
        return path.suffix in SHELL_EXT
    try:
        with (root / rel).open("rb") as handle:
            head = handle.read(128)
    except OSError:
        return False
    return bool(SHEBANG.match(head))


def is_hand_written(root: Path, rel: str) -> bool:
    """Not a generated file (header in line 1) and not an Alembic migration version."""
    with (root / rel).open(encoding="utf-8", errors="replace") as handle:
        first = handle.readline()
    return not is_generated_header(first) and not is_migration(rel)


def shell_scripts(root: Path, files: list[str]) -> list[str]:
    """Hand-written shell scripts, by extension or shebang (ADR 0009)."""
    return [rel for rel in files if is_shell_script(root, rel) and is_hand_written(root, rel)]


def load_sources(
    root: Path,
    files: list[str],
    test_globs: tuple[str, ...] = (),
    extensions: frozenset[str] = CODE_EXT,
    extra: frozenset[str] = frozenset(),
) -> list[Source]:
    """Sources with a suffix in `extensions`, plus the `extra` files (shell scripts without an extension)."""
    sources = []
    for rel in files:
        if PurePosixPath(rel).suffix not in extensions and rel not in extra:
            continue
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        lines = tuple(text.splitlines())
        generated = bool(lines) and is_generated_header(lines[0])
        counted = not generated and not is_migration(rel)
        is_test = is_test_path(rel) or _matches(rel, test_globs)
        sources.append(Source(rel, text, lines, is_test, counted, find_marker(lines)))
    return sources


def parse_python(source: Source) -> ast.Module | None:
    try:
        return ast.parse(source.text, filename=source.rel)
    except SyntaxError, ValueError:
        return None
