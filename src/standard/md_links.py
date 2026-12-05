"""R11 links: relative file links and `#anchor`s checked offline; external URLs collected for `--external`."""

import os
import re
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from standard.md_scan import Doc, strip_code_spans

INLINE = re.compile(
    r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*(<[^>\n]*>|[^\s()<>]*(?:\([^\s()]*\)[^\s()<>]*)*)"
    r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)"
)
REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
AUTOLINK = re.compile(r"<(https?://[^\s<>]+)>")
BARE_URL = re.compile(r"(?<![(<\w\"'=])https?://[^\s<>()\[\]\"'`]+")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
TEXT_KINDS = {"text", "item", "heading", "quote"}
MD_SUFFIXES = {".md", ".markdown"}

Finding = tuple[str, int, str]
Anchors = Callable[[str], set[str] | None]  # repo-relative markdown path -> its anchors (None: unreadable)


def link_targets(doc: Doc) -> Iterator[tuple[int, str]]:
    """(1-based line, target) of every inline link, image and reference definition outside code."""
    for index, line in enumerate(doc.lines):
        if doc.kind(index) not in TEXT_KINDS:
            continue
        plain = strip_code_spans(line)
        for match in INLINE.finditer(plain):
            yield index + 1, match.group(1).strip("<>").strip()
        reference = REFERENCE.match(plain)
        if reference:
            yield index + 1, reference.group(1).strip("<>")


def external_urls(doc: Doc) -> Iterator[tuple[int, str]]:
    """(line, url) of every http(s) link: inline, reference, <autolink> and bare URL."""
    seen: set[tuple[int, str]] = set()
    for line, target in link_targets(doc):
        if target.startswith(("http://", "https://")):
            seen.add((line, target))
            yield line, target
    for index, text in enumerate(doc.lines):
        if doc.kind(index) not in TEXT_KINDS:
            continue
        plain = strip_code_spans(text)
        for url in AUTOLINK.findall(plain) + [m.rstrip(".,;:!?*_") for m in BARE_URL.findall(plain)]:
            if (index + 1, url) not in seen:
                seen.add((index + 1, url))
                yield index + 1, url


def _resolve(root: Path, rel: str, path: str) -> str | None:
    """Repo-relative posix target of a link path, or None when it leaves the repo."""
    base = "" if path.startswith("/") else str(PurePosixPath(rel).parent)
    joined = os.path.normpath(os.path.join(base, path.lstrip("/")))
    if joined == ".." or joined.startswith("../") or os.path.isabs(joined):
        return None
    return PurePosixPath(joined).as_posix()


def _fold(text: str) -> str:
    """Letters without diacritics (l-stroke has no decomposition, so it is mapped by hand)."""
    text = text.replace("\u0142", "l").replace("\u0141", "L")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _anchor_hint(anchor: str, known: set[str]) -> str:
    """` (GitHub anchor: #x)` when the link only lost the diacritics of an existing heading."""
    match = sorted(a for a in known if _fold(a) == anchor and a != anchor)
    return f" (GitHub anchor: #{match[0]})" if match else ""


def _local(target: str) -> bool:
    return bool(target) and not SCHEME.match(target) and not target.startswith(("//", "{{", "${", "{%"))


def link_findings(root: Path, rel: str, doc: Doc, anchors_of: Anchors) -> list[Finding]:
    out: list[Finding] = []
    for line, target in link_targets(doc):
        if not _local(target):
            continue
        raw_path, _, raw_anchor = target.partition("#")
        path, anchor = unquote(raw_path.split("?")[0]), unquote(raw_anchor)
        dest = _resolve(root, rel, path) if path else rel
        if dest is None:
            continue
        if path and not (root / dest).exists():
            out.append(("link-file", line, target))
            continue
        if anchor and PurePosixPath(dest).suffix.lower() in MD_SUFFIXES and (root / dest).is_file():
            known = anchors_of(dest)
            if known is not None and anchor.lower() not in known:
                out.append(("link-anchor", line, target + _anchor_hint(anchor.lower(), known)))
    return out
