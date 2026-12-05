from pathlib import Path

import pytest

from standard.engine import run_check
from tests.helpers import found, lines, write_repo

PY_OK = 'def test_a() -> None:\n    """Defect: the thing breaks."""\n    assert True\n'
PY_BAD = 'def test_a() -> None:\n    """Just a test."""\n    assert True\n'
CODE = {"src/pkg/a/x.py": lines(30)}


def test_pytest_function_needs_defect_docstring(tmp_path: Path) -> None:
    """Defect: tests without a stated defect pile up (R6 is what keeps the suite critical-only)."""
    bad = write_repo(tmp_path / "bad", {**CODE, "tests/test_a.py": PY_BAD})
    good = write_repo(tmp_path / "good", {**CODE, "tests/test_a.py": PY_OK})
    assert "R6 tests/test_a.py" in found(bad)
    assert "R6 tests/test_a.py" not in found(good)


def test_empty_defect_is_no_defect(tmp_path: Path) -> None:
    """Defect: a bare `Defect:` with nothing after it satisfies R6 without stating what the test catches."""
    py = PY_OK.replace("Defect: the thing breaks.", "Defect:")
    js = "// Defect:\ntest('x', () => {\n  expect(1).toBe(1);\n});\n"
    errors = found(write_repo(tmp_path, {**CODE, "tests/test_a.py": py, "front/a.test.ts": js}))
    assert {"R6 tests/test_a.py", "R6 front/a.test.ts"} <= errors


def test_vitest_case_needs_defect_comment(tmp_path: Path) -> None:
    """Defect: vitest/Playwright cases escape R6 because only pytest was inspected."""
    bad = "test('x', () => {\n  expect(1).toBe(1);\n});\n"
    good = "// Defect: x breaks.\n" + bad
    errors_bad = found(write_repo(tmp_path / "bad", {**CODE, "front/a.test.ts": bad}))
    errors_good = found(write_repo(tmp_path / "good", {**CODE, "front/a.test.ts": good}))
    assert "R6 front/a.test.ts" in errors_bad
    assert "R6 front/a.test.ts" not in errors_good


def _py_test(body: str) -> str:
    return f'import pytest\n\n\ndef test_a() -> None:\n    """Defect: the thing breaks."""\n    {body}\n'


@pytest.mark.parametrize(
    ("body", "bad"),
    [
        ("assert 1 == 1", False),
        ("assert_valid(1)", False),
        ("self.assertEqual(1, 1)", False),
        ("with pytest.raises(ValueError):\n        int('x')", False),
        ("pytest.fail('no')", False),
        ("x = 1", True),
        ("print(len('x'))", True),
        ("check_valid(1)", False),
        ("subprocess.check_call(['true'])", True),
        ("subprocess.check_output(['true'])", True),
    ],
)
def test_python_test_needs_an_assertion(tmp_path: Path, body: str, bad: bool) -> None:
    """Defect: a test that cannot fail (no assert, no raises, no assert helper) passes as protection."""
    root = write_repo(tmp_path, {**CODE, "tests/test_a.py": _py_test(body)})
    assert ("R6 tests/test_a.py" in found(root)) is bad
    if bad:
        assert "has no assertion (R6: a test must be able to fail)" in run_check(root).errors[0].message


def test_js_wrapped_opener_keeps_its_body(tmp_path: Path) -> None:
    """Defect: a Prettier-wrapped `test("x", async ({\\n page,\\n}) => {` ends the block at `}) => {`, so every
    assertion in a wrapped Playwright test is missed and the check floods false positives."""
    text = '// Defect: x.\ntest("x", async ({\n  page,\n}) => {\n  await expect(page).toHaveTitle("a");\n});\n'
    assert "R6 front/a.test.ts" not in found(write_repo(tmp_path, {**CODE, "front/a.test.ts": text}))


@pytest.mark.parametrize(
    ("body", "bad"),
    [
        ("  expect(1).toBe(1);", False),
        ("  await expect(page).toHaveScreenshot();", False),
        ("  assertVisible(page);", False),
        ("  const x = 1;", True),
        ("  await page.getByRole('button').check();", True),
        ("  expect.soft(x).toBe(1);", False),
        ("  assert.equal(1, 1);", False),
        ("  checkVisible(page);", False),
        ("  checkbox.click();", True),
        ("  const n = expected.length;", True),
    ],
)
def test_js_test_needs_an_assertion(tmp_path: Path, body: str, bad: bool) -> None:
    """Defect: a vitest/Playwright case without expect/assert passes while checking nothing, and the next test's
    expect is wrongly credited to it."""
    first = f"// Defect: x breaks.\ntest('x', () => {{\n{body}\n}});\n"
    text = first + "\n// Defect: y breaks.\ntest('y', () => {\n  expect(2).toBe(2);\n});\n"
    errors = found(write_repo(tmp_path, {**CODE, "front/a.test.ts": text}))
    assert ("R6 front/a.test.ts" in errors) is bad
