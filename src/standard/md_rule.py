"""R11: markdown structure, links/anchors and frontmatter; one baselinable violation per (file, check)."""

import re
from functools import cache
from pathlib import Path, PurePosixPath

from standard.config import Config
from standard.md_external import DEAD, HTTP_ERROR, check_urls, default_cache
from standard.md_frontmatter import check_frontmatter
from standard.md_links import external_urls, link_findings
from standard.md_scan import Doc, anchors, scan
from standard.md_structure import Finding, fix_text, structure_findings
from standard.model import Violation

SUFFIXES = {".md", ".markdown"}
VENDOR_DIRS = frozenset({"vendor", "third_party", "site-packages", "fixtures", "testdata", "__snapshots__"})
GENERATED = re.compile(r"<!--.*\b(generated|generowane|do not edit|nie edytuj)", re.IGNORECASE)
HEAD_LINES = 5  # a generated marker is looked for in the first lines of the body (after any frontmatter)
HINTS = {
    "trailing-whitespace": "`standard fix --rule R11`",
    "final-newline": "`standard fix --rule R11`",
    "blank-around-heading": "`standard fix --rule R11`",
    "blank-around-fence": "`standard fix --rule R11`",
    "blank-before-list": "`standard fix --rule R11`",
}


def markdown_files(root: Path, files: list[str], cfg: Config) -> list[str]:
    """Checked markdown: not vendored, not in `[markdown] skip`, not marked `<!-- generated ... -->`."""
    out = []
    for rel in files:
        path = PurePosixPath(rel)
        if path.suffix.lower() not in SUFFIXES or VENDOR_DIRS.intersection(path.parts[:-1]):
            continue
        if any(path.full_match(glob) for glob in cfg.markdown_skip):
            continue
        if not _generated((root / rel).read_text(encoding="utf-8", errors="replace")):
            out.append(rel)
    return out


def _generated(text: str) -> bool:
    doc = scan(text)
    start = doc.front[1] + 1 if doc.front else 0
    return any(GENERATED.search(line) for line in doc.lines[start : start + HEAD_LINES])


def _front_findings(rel: str, doc: Doc, cfg: Config) -> list[Finding]:
    required = sorted({key for glob, keys in cfg.frontmatter if PurePosixPath(rel).full_match(glob) for key in keys})
    if doc.front_unclosed:
        return [("frontmatter", 1, "frontmatter `---` never closed")]
    if doc.front is None:
        return [("frontmatter", 1, f"frontmatter required here (keys {', '.join(required)})")] if required else []
    problems, keys = check_frontmatter(doc.lines[1 : doc.front[1]])
    out: list[Finding] = [("frontmatter", index + 2, msg) for index, msg in problems]
    missing = [key for key in required if key not in keys]
    if missing:
        out.append(("frontmatter", 1, f"missing required key(s): {', '.join(missing)}"))
    return out


def _violations(rel: str, findings: list[Finding]) -> list[Violation]:
    grouped: dict[str, list[Finding]] = {}
    for item in findings:
        grouped.setdefault(item[0], []).append(item)
    out = []
    for key, items in sorted(grouped.items()):
        lines = sorted(line for _, line, _ in items)
        details = "; ".join(f"{line}: {detail}" for _, line, detail in sorted(items, key=lambda i: i[1])[:3] if detail)
        msg = f"[{key}] {len(items)} problem(s)" + (f" ({details})" if details else f" (lines {lines[:5]})")
        hint = HINTS.get(key)
        out.append(Violation("R11", rel, lines[0], msg + (f"; {hint}" if hint else ""), key=key, value=len(items)))
    return out


def _docs(root: Path, rels: list[str]) -> dict[str, Doc]:
    return {rel: scan((root / rel).read_text(encoding="utf-8", errors="replace")) for rel in rels}


def check_markdown(root: Path, files: list[str], cfg: Config) -> list[Violation]:
    docs = _docs(root, markdown_files(root, files, cfg))

    @cache
    def anchors_of(rel: str) -> set[str] | None:
        if rel in docs:
            return anchors(docs[rel])
        try:
            return anchors(scan((root / rel).read_text(encoding="utf-8", errors="replace")))
        except OSError:
            return None

    out = []
    for rel, doc in docs.items():
        findings = structure_findings(doc) + link_findings(root, rel, doc, anchors_of) + _front_findings(rel, doc, cfg)
        out += _violations(rel, findings)
    return out


def check_external(
    root: Path, files: list[str], cfg: Config, cache_path: Path | None
) -> tuple[list[Violation], tuple[str, ...]]:
    """Dead URLs (404/410) as non-baselinable errors; unreachable or refused ones as warnings."""
    found: dict[str, list[tuple[str, int]]] = {}
    for rel, doc in _docs(root, markdown_files(root, files, cfg)).items():
        for line, url in external_urls(doc):
            if url.startswith(cfg.external_ignore):
                continue
            found.setdefault(url, []).append((rel, line))
    status = check_urls(set(found), cache_path or default_cache())
    errors, warnings = [], []
    for url, where in sorted(found.items()):
        code = status.get(url)
        if code in DEAD:
            errors += [
                Violation(
                    "R11", rel, line, f"[link-external] {url} -> HTTP {code}", key="link-external", baselinable=False
                )
                for rel, line in where
            ]
        elif code is None or code >= HTTP_ERROR:
            warnings.append(f"R11 {where[0][0]}:{where[0][1]} {url} -> {code or 'unreachable'} (not judged)")
    return errors, tuple(warnings)


def fix_markdown(root: Path, files: list[str], cfg: Config) -> list[str]:
    """Apply the safe R11 rewrites; returns the changed paths."""
    changed = []
    for rel in markdown_files(root, files, cfg):
        path = root / rel
        text = path.read_bytes().decode("utf-8", errors="surrogateescape")  # keeps CRLF line endings
        fixed = fix_text(text)
        if fixed != text:
            path.write_bytes(fixed.encode("utf-8", errors="surrogateescape"))
            changed.append(rel)
    return changed
