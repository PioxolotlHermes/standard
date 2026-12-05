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
# `x.test.mjs`/`.cjs` (node:test) are not counted as tests yet: that turns existing repos red (decision pending)
TEST_JS_EXT = JS_EXT - {".mjs", ".cjs"}
SKIP_DIRS = frozenset(
    {".git", "node_modules", ".venv", "venv", "__pycache__", ".svelte-kit", "build", "dist", ".mypy_cache"}
    | {".ruff_cache", ".pytest_cache", "test-results", "playwright-report", ".tox"}
)
GENERATED = ("# generated", "// generated")
MARKER = re.compile(r"(?:#|//|/\*|<!--)\s*standard:\s*R2\b(.*)$")
MARKER_SCAN = 5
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


def is_test_path(rel: str) -> bool:
    path = PurePosixPath(rel)
    name = path.name
    if "tests" in path.parts[:-1] or any(part.startswith("e2e") for part in path.parts[:-1]):
        return True
    if any(name.endswith(f"{kind}{ext}") for kind in (".test", ".spec") for ext in TEST_JS_EXT):
        return True
    return name.startswith("test_") and name.endswith(".py")


def _matches(rel: str, globs: tuple[str, ...]) -> bool:
    return any(PurePosixPath(rel).full_match(g) for g in globs)


def _is_migration(rel: str) -> bool:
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


def load_sources(root: Path, files: list[str], test_globs: tuple[str, ...] = ()) -> list[Source]:
    sources = []
    for rel in files:
        if PurePosixPath(rel).suffix not in CODE_EXT:
            continue
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        lines = tuple(text.splitlines())
        generated = bool(lines) and lines[0].strip() in GENERATED
        counted = not generated and not _is_migration(rel)
        is_test = is_test_path(rel) or _matches(rel, test_globs)
        sources.append(Source(rel, text, lines, is_test, counted, find_marker(lines)))
    return sources


def parse_python(source: Source) -> ast.Module | None:
    try:
        return ast.parse(source.text, filename=source.rel)
    except SyntaxError, ValueError:
        return None
