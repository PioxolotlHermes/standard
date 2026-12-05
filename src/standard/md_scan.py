"""R11: a line-level markdown model (frontmatter, code, headings, list starts) for the checks and the fixer."""

import re
from dataclasses import dataclass, field

FRONT_OPEN = "---"
FRONT_CLOSE = ("---", "...")
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
HR = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
ITEM = re.compile(r"^(\s*)(?:[-*+]|(\d{1,9})[.)])[ \t]+\S")
INLINE_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
HTML_ANCHOR = re.compile(r"""<a\s[^>]*?(?:name|id)\s*=\s*["']([^"']+)["']|\sid\s*=\s*["']([^"']+)["']""")
CODE_SPAN = re.compile(r"(`+)(.+?)\1")
CODE_INDENT = 4  # an indented code block starts at 4 spaces
ITEM_BODY = 2  # a line indented this much after a blank line still belongs to the list item


@dataclass(frozen=True)
class Heading:
    start: int  # 0-based index of the (first) text line
    end: int  # 0-based index of the last line (the underline of a setext heading)
    level: int
    text: str


@dataclass
class Doc:
    """Kinds per line: front, fence, code, comment, blank, quote, heading, item, hr, text."""

    lines: tuple[str, ...]
    text: str
    kinds: list[str] = field(default_factory=list)
    front: tuple[int, int] | None = None  # (0, index of the closing line)
    front_unclosed: bool = False
    headings: list[Heading] = field(default_factory=list)
    fences: list[tuple[int, int | None]] = field(default_factory=list)  # (open, close or None)
    list_breaks: list[int] = field(default_factory=list)  # list items that start right after a paragraph line

    def kind(self, index: int) -> str:
        """Kind of a line; outside the document counts as blank."""
        return self.kinds[index] if 0 <= index < len(self.kinds) else "blank"


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def strip_code_spans(line: str) -> str:
    """Inline code replaced by spaces (keeps columns), so links and markup inside `code` are ignored."""
    return CODE_SPAN.sub(lambda m: " " * len(m.group(0)), line)


def slug(text: str) -> str:
    """GitHub heading anchor (github-slugger): inline markup dropped, lowercase, letters (Polish too) kept."""
    text = INLINE_LINK.sub(r"\1", text)
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(doc: Doc) -> set[str]:
    """Every anchor a link may target: heading slugs (duplicates get -1, -2, ...) and explicit HTML ids."""
    out: set[str] = set()
    seen: dict[str, int] = {}
    for heading in doc.headings:
        base = slug(heading.text)
        count = seen.get(base, 0)
        seen[base] = count + 1
        out.add(base if count == 0 else f"{base}-{count}")
    for line in doc.lines:
        for match in HTML_ANCHOR.finditer(line):
            out.add((match.group(1) or match.group(2)).lower())
    return out


def _front(doc: Doc) -> int:
    """Mark the frontmatter; returns the first body line index."""
    lines = doc.lines
    if not lines or lines[0].rstrip() != FRONT_OPEN:
        return 0
    for index in range(1, len(lines)):
        if lines[index].rstrip() in FRONT_CLOSE:
            doc.front = (0, index)
            doc.kinds.extend(["front"] * (index + 1))
            return index + 1
    doc.front_unclosed = True
    return 0


@dataclass
class _State:
    fence: tuple[str, int, int] | None = None  # (char, length, open index)
    comment: bool = False
    in_list: bool = False


def _closes(line: str, fence: tuple[str, int, int]) -> bool:
    match = FENCE.match(line)
    return bool(
        match and match.group(2)[0] == fence[0] and len(match.group(2)) >= fence[1] and not match.group(3).strip()
    )


def _inside_block(doc: Doc, state: _State, index: int, line: str) -> bool:
    """Lines owned by an open fence or HTML comment."""
    if state.fence:
        if _closes(line, state.fence):
            doc.kinds.append("fence")
            doc.fences.append((state.fence[2], index))
            state.fence = None
        else:
            doc.kinds.append("code")
        return True
    if state.comment:
        doc.kinds.append("comment")
        state.comment = "-->" not in line
        return True
    return False


def _opens_block(doc: Doc, state: _State, index: int, line: str) -> bool:
    """Fence openers, HTML comments, indented code."""
    fence = FENCE.match(line)
    if fence and not (fence.group(2)[0] == "`" and "`" in fence.group(3)):
        doc.kinds.append("fence")
        state.fence = (fence.group(2)[0], len(fence.group(2)), index)
        state.in_list = state.in_list and bool(fence.group(1))
        return True
    if line.lstrip().startswith("<!--"):
        doc.kinds.append("comment")
        state.comment = "-->" not in line.split("<!--", 1)[1]
        return True
    if indent_of(line) >= CODE_INDENT and not state.in_list and doc.kind(index - 1) in {"blank", "code"}:
        doc.kinds.append("code")
        return True
    return False


def _setext(doc: Doc, index: int, line: str) -> bool:
    """`Text` + `===`/`---` underline: the paragraph above becomes a heading."""
    match = SETEXT.match(line)
    if not match or doc.kind(index - 1) != "text":
        return False
    start = index - 1
    while doc.kind(start - 1) == "text":
        start -= 1
    for at in range(start, index):
        doc.kinds[at] = "heading"
    doc.kinds.append("heading")
    level = 1 if match.group(1)[0] == "=" else 2
    doc.headings.append(Heading(start, index, level, " ".join(s.strip() for s in doc.lines[start:index])))
    return True


def _leaf(doc: Doc, state: _State, index: int, line: str) -> None:
    """Headings, rules, list items and paragraph text."""
    atx = ATX.match(line)
    item = ITEM.match(line)
    if atx:
        doc.kinds.append("heading")
        doc.headings.append(Heading(index, index, len(atx.group(1)), re.sub(r"[ \t]+#+$", "", atx.group(2) or "")))
        state.in_list = False
    elif _setext(doc, index, line):
        state.in_list = False
    elif HR.match(line):
        doc.kinds.append("hr")
    elif item and (state.in_list or doc.kind(index - 1) != "text" or item.group(2) in {None, "1"}):
        if not state.in_list and doc.kind(index - 1) == "text":
            doc.list_breaks.append(index)
        doc.kinds.append("item")
        state.in_list = True
    else:
        if state.in_list and doc.kind(index - 1) == "blank" and indent_of(line) < ITEM_BODY:
            state.in_list = False
        doc.kinds.append("text")


def scan(text: str) -> Doc:
    doc = Doc(tuple(text.splitlines()), text)
    state = _State()
    for index in range(_front(doc), len(doc.lines)):
        line = doc.lines[index]
        if _inside_block(doc, state, index, line):
            continue
        if not line.strip():
            doc.kinds.append("blank")
        elif line.lstrip().startswith(">"):
            doc.kinds.append("quote")
        elif not _opens_block(doc, state, index, line):
            _leaf(doc, state, index, line)
    if state.fence:
        doc.fences.append((state.fence[2], None))
    return doc
