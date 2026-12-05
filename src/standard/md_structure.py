"""R11 structure checks (headings, blank lines, fences, whitespace) and the safe `standard fix --rule R11` rewrite."""

from standard.md_scan import Doc, scan

Finding = tuple[str, int, str]  # (check key, 1-based line, detail)
HARD_BREAK = "  "  # exactly two trailing spaces end a line with <br> (markdown hard break): allowed
PADDED = {"blank", "front"}  # a heading/fence/list may touch these without a blank line


def _bad_trailing(doc: Doc, index: int) -> bool:
    line = doc.lines[index]
    if line == line.rstrip() or doc.kinds[index] == "code":
        return False
    hard_break = line.endswith(HARD_BREAK) and not line.endswith("   ") and line.strip() != ""
    return not (hard_break and doc.kinds[index] in {"text", "item", "quote"})


def _needs_blank(doc: Doc) -> tuple[set[int], set[int]]:
    """Line indices that need a blank line (before, after): headings, fences, lists interrupting a paragraph."""
    before: set[int] = set(doc.list_breaks)
    after: set[int] = set()
    blocks = [(h.start, h.end) for h in doc.headings] + [(o, c) for o, c in doc.fences if c is not None]
    for start, end in blocks:
        if start > 0 and doc.kind(start - 1) not in PADDED:
            before.add(start)
        if end + 1 < len(doc.lines) and doc.kind(end + 1) not in PADDED:
            after.add(end)
    return before, after


def _heading_findings(doc: Doc) -> list[Finding]:
    out: list[Finding] = []
    titled = doc.front is not None and any(line.startswith("title:") for line in doc.lines[1 : doc.front[1]])
    first = doc.headings[0] if doc.headings else None
    if first and first.level != 1 and not titled:
        out.append(("heading-first", first.start + 1, f"first heading is H{first.level}, expected H1"))
    out += [("heading-single-h1", h.start + 1, "second H1") for h in doc.headings if h.level == 1][1:]
    for prev, cur in zip(doc.headings, doc.headings[1:], strict=False):
        if cur.level > prev.level + 1:
            out.append(("heading-increment", cur.start + 1, f"H{prev.level} -> H{cur.level}"))
    return out


def structure_findings(doc: Doc) -> list[Finding]:
    out = _heading_findings(doc)
    before, after = _needs_blank(doc)
    heading_lines = {h.start for h in doc.headings} | {h.end for h in doc.headings}
    for index in sorted(before | after):
        if index in heading_lines:
            key = "blank-around-heading"
        elif index in doc.list_breaks:
            key = "blank-before-list"
        else:
            key = "blank-around-fence"
        out.append((key, index + 1, "missing blank line " + ("before" if index in before else "after")))
    out += [("fence-unclosed", o + 1, "code fence never closed") for o, c in doc.fences if c is None]
    out += [("trailing-whitespace", i + 1, "") for i in range(len(doc.lines)) if _bad_trailing(doc, i)]
    if doc.text and not doc.text.endswith("\n"):
        out.append(("final-newline", len(doc.lines), "no newline at end of file"))
    return out


def fix_text(text: str) -> str:
    """Strip bad trailing whitespace, add blank lines around headings/fences/lists, end with one newline."""
    doc = scan(text)
    before, after = _needs_blank(doc)
    out: list[str] = []
    for index, line in enumerate(doc.lines):
        if index in before and out and out[-1].strip():
            out.append("")
        out.append(line.rstrip() if _bad_trailing(doc, index) else line)
        if index in after:
            out.append("")
    while out and not out[-1].strip() and doc.kind(len(doc.lines) - 1) != "code":
        out.pop()
    newline = "\r\n" if "\r\n" in text else "\n"
    return newline.join(out) + newline if out else ""
