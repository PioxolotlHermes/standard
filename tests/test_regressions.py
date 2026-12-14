"""Critical paths that review S9 found unguarded (mutants that survived the suite, P2-9)."""

import json
from pathlib import Path

from standard.cli import main
from tests.helpers import CONFIG, found, git, git_init, lines, write_repo

TESTKIT = CONFIG + '\n[tests]\nglobs = ["src/pkg/testkit/**"]\n'


def test_root_module_importing_test_support_is_red(tmp_path: Path) -> None:
    """Defect: the composition root (allowed to import anything) imports a test-support module and ships it (M20)."""
    files = {"src/pkg/testkit/fake.py": "x = 1\n", "src/pkg/web/app.py": "from pkg.testkit import fake\n"}
    assert "R1 src/pkg/web/app.py" in found(write_repo(tmp_path, files, TESTKIT))


def test_long_method_is_red(tmp_path: Path) -> None:
    """Defect: R3 measures only module-level functions, so a 60-line method passes (M22)."""
    method = "class A:\n    def f(self) -> None:\n" + lines(60, "        x = 1")
    assert "R3 src/pkg/a/x.py" in found(write_repo(tmp_path, {"src/pkg/a/x.py": method}))


def test_shrink_never_raises_an_entry(tmp_path: Path) -> None:
    """Defect: `baseline --shrink` records a grown file at its new size, so debt grows through the shrink path (M33)."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": lines(460)})
    row = {"rule": "R2", "path": "src/pkg/a/x.py", "key": "", "value": 450}
    (root / "standard-baseline.json").write_text(json.dumps([row]), encoding="utf-8")
    assert main(["baseline", "--shrink", "--root", str(root)]) == 0
    assert json.loads((root / "standard-baseline.json").read_text(encoding="utf-8")) == [row]


def test_symlinked_file_is_not_counted_twice_or_outside(tmp_path: Path) -> None:
    """Defect: a symlink to a file outside the repo is read as repo code (M12)."""
    outside = tmp_path / "outside.py"
    outside.write_text(lines(500), encoding="utf-8")
    root = write_repo(tmp_path / "repo", {"src/pkg/a/x.py": "x = 1\n"})
    (root / "src/pkg/a/link.py").symlink_to(outside)
    assert found(root) == set()


def test_untracked_file_is_checked(tmp_path: Path) -> None:
    """Defect: in a git repo only tracked files are listed, so a new file is never checked before `git add` (M26)."""
    root = write_repo(tmp_path, {"src/pkg/a/x.py": "x = 1\n"})
    git_init(root)
    (root / "src/pkg/a/new.py").write_text(lines(401), encoding="utf-8")
    (root / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (root / "src/pkg/a/ignored.py").write_text(lines(401), encoding="utf-8")
    git(root, "status")
    assert found(root) == {"R2 src/pkg/a/new.py"}


def test_skipped_js_test_needs_a_defect_but_no_assertion(tmp_path: Path) -> None:
    """Defect: a skipped JS test (placeholder) is flagged for its empty body, or escapes the `// Defect:` rule (M21)."""
    text = "test.sk" + "ip('x', () => {\n  run();\n});\n"
    front = CONFIG + '\n[front]\ndirs = ["front"]\n'  # measured by ESLint, so no UNMEASURED js finding
    assert "R6 front/a.test.ts" in found(write_repo(tmp_path / "bare", {"front/a.test.ts": text}, front))
    ok = found(write_repo(tmp_path / "ok", {"front/a.test.ts": "// Defect: x breaks.\n" + text}, front))
    assert {e for e in ok if not e.startswith("R8")} == set()  # R8: the fixture has no synced ESLint config
