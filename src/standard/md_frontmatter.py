"""R11 frontmatter: a conservative YAML check (stdlib only, no PyYAML) - flags only what YAML itself rejects."""

import re
from dataclasses import dataclass, field

KEY = re.compile(
    r"""^(?P<key>"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"?:,\[\]{}&*!|>%@`-][^#]*?|-\S[^#]*?)[ \t]*:"""
    r"""(?:[ \t]+(?P<value>.*)|[ \t]*$)"""
)
BLOCK_SCALAR = re.compile(r"^[|>][-+0-9]*[ \t]*(#.*)?$")
COMMENT = re.compile(r"[ \t]+#.*$")
CLOSERS = {"[": "]", "{": "}"}

Problem = tuple[int, str]  # (0-based line index inside the frontmatter body, message)


@dataclass
class _Scan:
    problems: list[Problem] = field(default_factory=list)
    contexts: list[tuple[int, set[str]]] = field(default_factory=list)  # (indent, keys seen) per open mapping
    top_keys: list[str] = field(default_factory=list)
    block: int | None = None  # indent of the key that opened a `|`/`>` block scalar
    plain: int | None = None  # indent of the key whose plain scalar may continue on deeper lines
    open_quote: str = ""  # quote char of a multi-line quoted scalar
    flow_depth: int = 0  # open [ / { of a multi-line flow collection
    opened: bool = False  # the previous entry had an empty value: a deeper block may follow


def _quoted_end(text: str, quote: str) -> int:
    """Index just past the closing quote of a scalar starting at text[0], or -1 when it does not close."""
    index = 1
    while index < len(text):
        char = text[index]
        if quote == '"' and char == "\\":
            index += 2
            continue
        if char == quote:
            if quote == "'" and text[index + 1 : index + 2] == "'":
                index += 2
                continue
            return index + 1
        index += 1
    return -1


def _flow_depth(text: str, depth: int) -> tuple[int, int]:
    """(depth after `text`, index just past the outermost closer or -1)."""
    index = 0
    while index < len(text):
        char = text[index]
        if char in "\"'":
            end = _quoted_end(text[index:], char)
            if end < 0:
                return depth, -1
            index += end
            continue
        depth += 1 if char in "[{" else -1 if char in "]}" else 0
        if depth == 0 and char in "]}":
            return 0, index + 1
        index += 1
    return depth, -1


def _value(state: _Scan, index: int, indent: int, value: str) -> None:
    """Check a scalar/collection value and set the continuation state it opens."""
    text = COMMENT.sub("", value).strip() if not value.startswith(("'", '"')) else value.strip()
    state.opened = not text
    if not text:
        return
    if BLOCK_SCALAR.match(text):
        state.block = indent
    elif text[0] in "\"'":
        end = _quoted_end(text, text[0])
        if end < 0:
            state.open_quote = text[0]
        elif COMMENT.sub("", " " + text[end:]).strip():
            state.problems.append((index, f"text after the closing quote: {text[end:].strip()!r}"))
    elif text[0] in CLOSERS:
        depth, end = _flow_depth(text, 0)
        if depth > 0:
            state.flow_depth = depth
        elif end >= 0 and text[end:].strip():
            state.problems.append((index, f"text after the flow collection: {text[end:].strip()!r}"))
    elif text[0] in "@`":
        state.problems.append((index, f"a plain value cannot start with {text[0]!r} (quote it)"))
    elif re.search(r":(\s|$)", text) or text == "-" or text.startswith("- "):
        state.problems.append((index, "plain value contains ': ' or starts with '- ' (quote it)"))
    else:
        state.plain = indent


def _key(state: _Scan, index: int, indent: int, key: str, value: str) -> None:
    while state.contexts and state.contexts[-1][0] > indent:
        state.contexts.pop()
    if not state.contexts or state.contexts[-1][0] < indent:
        if state.contexts and not state.opened:
            state.problems.append((index, "indented key without a parent `key:` above"))
        state.contexts.append((indent, set()))
    name = key.strip("\"'")
    keys = state.contexts[-1][1]
    if name in keys:
        state.problems.append((index, f"duplicate key {name!r}"))
    keys.add(name)
    if indent == 0:
        state.top_keys.append(name)
    _value(state, index, indent, value)


def _entry(state: _Scan, index: int, indent: int, content: str) -> None:
    """One `key: value` or `- item` line."""
    if content == "-" or content.startswith("- "):
        while state.contexts and state.contexts[-1][0] > indent:
            state.contexts.pop()
        rest = content[1:].lstrip()
        inner = indent + len(content) - len(rest)
        state.opened = True
        if KEY.match(rest):
            _entry(state, index, inner, rest)
        else:
            _value(state, index, inner, rest)
        return
    match = KEY.match(content)
    if match:
        _key(state, index, indent, match.group("key"), match.group("value") or "")
    else:
        state.problems.append((index, f"not a `key: value` line: {content[:40]!r}"))


def _continues(state: _Scan, index: int, line: str, indent: int) -> bool:
    """Lines that belong to a block scalar, a multi-line quoted/flow value or a plain scalar."""
    if state.block is not None:
        if not line.strip() or indent > state.block:
            return True
        state.block = None
    if state.open_quote:
        if _quoted_end(state.open_quote + line, state.open_quote) >= 0:
            state.open_quote = ""
        return True
    if state.flow_depth:
        state.flow_depth = _flow_depth(line, state.flow_depth)[0]
        return True
    if state.plain is not None and line.strip() and indent > state.plain:
        if re.search(r":(\s|$)", COMMENT.sub("", line)):
            state.problems.append((index, "mapping inside a plain scalar (quote the value above)"))
        return True
    state.plain = None
    return False


def check_frontmatter(body: tuple[str, ...]) -> tuple[list[Problem], list[str]]:
    """(problems, top-level keys) of the lines between the `---` delimiters."""
    state = _Scan()
    for index, line in enumerate(body):
        indent = len(line) - len(line.lstrip(" "))
        if _continues(state, index, line, indent):
            continue
        content = line.strip()
        if not content or content.startswith("#"):
            continue
        if line[indent : indent + 1] == "\t":
            state.problems.append((index, "tab in indentation (YAML allows spaces only)"))
            continue
        _entry(state, index, indent, content)
    if state.open_quote or state.flow_depth:
        state.problems.append((len(body) - 1, "quoted value or [ / { collection never closed"))
    return state.problems, state.top_keys
