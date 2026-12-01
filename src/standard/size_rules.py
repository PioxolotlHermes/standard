"""R2 (file size) and R3 (Python function size). R4/TS function size belong to ruff/ESLint (R8)."""

import ast
from collections.abc import Iterator
from dataclasses import replace

from standard.files import Source, parse_python
from standard.model import Violation
from standard.overrides import Limits

MIN_REASON = 15


def _file_size(src: Source, limits: Limits) -> list[Violation]:
    """A `standard: R2 <reason>` header lifts the limit up to the ceiling; a marker without a reason is void."""
    size, marker = len(src.lines), src.marker
    if marker and len(marker[1]) < MIN_REASON:
        msg = f"R2 marker without a reason (at least {MIN_REASON} characters: why this file cannot be split)"
        return [Violation("R2", src.rel, marker[0], msg, key="marker"), *_file_size(replace(src, marker=None), limits)]
    if marker:
        text = f"{size} lines exceed the {limits.marked_lines}-line ceiling even with an R2 marker; split the file"
        return (
            [Violation("R2", src.rel, limits.marked_lines + 1, text, value=size)] if size > limits.marked_lines else []
        )
    limit = limits.test_lines if src.is_test else limits.code_lines
    if size > limit:
        text = f"{size} lines (limit {limit}); split the file, or justify it with a `standard: R2 <reason>` header"
        return [Violation("R2", src.rel, limit + 1, text, value=size)]
    return []


def check_file_sizes(sources: list[Source], limits: Limits) -> list[Violation]:
    return [v for src in sources if src.counted for v in _file_size(src, limits)]


def python_functions(tree: ast.Module) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Every function with its dotted qualified name (classes and enclosing functions included)."""
    stack: list[tuple[str, ast.AST]] = [("", tree)]
    while stack:
        prefix, parent = stack.pop()
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                name = prefix + node.name
                if not isinstance(node, ast.ClassDef):
                    yield name, node
                stack.append((name + ".", node))
            else:
                stack.append((prefix, node))


def check_function_sizes(sources: list[Source], limits: Limits) -> list[Violation]:
    out = []
    for src in sources:
        tree = parse_python(src) if src.suffix == ".py" and src.counted else None
        for name, node in python_functions(tree) if tree else ():
            size = (node.end_lineno or node.lineno) - node.lineno + 1
            if size > limits.function_lines:
                msg = f"function {name} has {size} lines (limit {limits.function_lines}); split it"
                out.append(Violation("R3", src.rel, node.lineno, msg, key=name, value=size))
    return out
