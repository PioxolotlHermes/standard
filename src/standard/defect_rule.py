"""R6: only critical tests - every test states its `Defect:` and contains an assertion (it must be able to fail)."""

import ast
import re

from standard.files import JS_EXT, Source, parse_python
from standard.model import Violation
from standard.size_rules import python_functions

CASE = re.compile(r"""^\s*(?:test|it)(?:\.(?:only|skip|fixme|fail|slow))?\s*\(\s*(?:['"`]([^'"`]*))?""")
UNCHECKED_CASE = re.compile(r"^\s*(?:test|it)\.(?:skip|fixme)\b")
CONTINUES = ("{", "(", "[", ",", "=>")
HELPER_PREFIXES = ("assert_", "check_", "expect_")
NOT_ASSERTING = {"check_call", "check_output"}  # subprocess: runs a command, asserts nothing about the code under test
PYTEST_ASSERTING = {"raises", "warns", "fail"}
# expect(...), expect.soft(...), assert(...), assert.equal(...), helpers assertX/expectX/checkX called as functions;
# not `.check()` actions, `checkbox.click()` or `expected.length`
JS_ASSERTION = re.compile(
    r"(?<![\w.])(?:(?:expect|assert)(?:\.\w+)*\s*\(|(?:expect|assert|check)[A-Z_]\w*\s*\()|toHaveScreenshot"
)
DEFECT = re.compile(r"Defect:\s*\S")  # `Defect:` followed by what the test catches, not left empty


def _has_python_assertion(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.Assert):
            return True
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute | ast.Name)):
            continue
        callee = node.func
        name = callee.attr if isinstance(callee, ast.Attribute) else callee.id
        owner = callee.value.id if isinstance(callee, ast.Attribute) and isinstance(callee.value, ast.Name) else ""
        if (name.startswith(HELPER_PREFIXES) and name not in NOT_ASSERTING) or (
            owner == "pytest" and name in PYTEST_ASSERTING
        ):
            return True
        if owner in {"self", "cls"} and name.startswith(("assert", "fail")):
            return True
    return False


def _python_cases(src: Source) -> list[Violation]:
    tree = parse_python(src)
    out = []
    for name, node in python_functions(tree) if tree else ():
        if not node.name.startswith("test_"):
            continue
        if not DEFECT.search(ast.get_docstring(node) or ""):
            msg = f'test {name} lacks a docstring with "Defect: <what it catches>"'
            out.append(Violation("R6", src.rel, node.lineno, msg, key=name))
        if not _has_python_assertion(node):
            msg = f"test {name} has no assertion (R6: a test must be able to fail)"
            out.append(Violation("R6", src.rel, node.lineno, msg, key=name))
    return out


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _js_block(lines: tuple[str, ...], start: int) -> list[str]:
    """Lines of the test starting at `start`: up to its closing line at the same indentation (heuristic, see below)."""
    base, block = _indent(lines[start]), [lines[start]]
    for line in lines[start + 1 :]:
        if line.strip() and _indent(line) <= base:
            if not line.lstrip().startswith(("}", ")")):
                break
            block.append(line)
            if not line.rstrip().endswith(CONTINUES):  # `}) => {` of a wrapped opener keeps the block going
                break
            continue
        block.append(line)
    return block


def _js_cases(src: Source) -> list[Violation]:
    """JS/TS cases. The assertion check is a formatter-style heuristic, not a parser: a test spans from its
    `test(`/`it(` line to the closing `})` at the same indentation (a wrapped opener ending `}) => {` continues the
    block), so unformatted code (a body indented like the opener) may be mis-measured and an assertion inside a helper
    with another name is not seen; `test.each(...)(` is not seen at all."""
    out = []
    for number, line in enumerate(src.lines):
        match = CASE.match(line)
        if not match:
            continue
        title = match.group(1) or "test"
        window = src.lines[max(0, number - 3) : number + 2]
        if not any(DEFECT.search(text) for text in window):
            out.append(Violation("R6", src.rel, number + 1, f'test "{title}" lacks a // Defect: comment', key=title))
        if not UNCHECKED_CASE.match(line) and not JS_ASSERTION.search("\n".join(_js_block(src.lines, number))):
            msg = f'test "{title}" has no assertion (R6: a test must be able to fail)'
            out.append(Violation("R6", src.rel, number + 1, msg, key=title))
    return out


def check_defects(sources: list[Source]) -> list[Violation]:
    out: list[Violation] = []
    for src in sources:
        if not (src.is_test and src.counted):
            continue
        if src.suffix == ".py":
            out += _python_cases(src)
        elif src.suffix in JS_EXT:
            out += _js_cases(src)
    return out
