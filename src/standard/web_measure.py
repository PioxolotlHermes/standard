"""R8 for HTML and CSS: html-validate and stylelint from the shared node kit (ADR 0010).

The checker stays stdlib-only: the node kit ESLint uses (ADR 0007) also pins html-validate and stylelint, so one
`npm ci` serves all three. Findings become one R8 violation per (file, rule) with the count as value, like shellcheck
(ADR 0009), so the baseline freezes the count. When a linter cannot run, one UNMEASURED `html:R8` / `css:R8`
violation says why and the baselined entries of that linter are held, never stale. R1/R3/R4 have no meaning for
markup and stylesheets (no modules, no functions): a note says so instead of pretending, and another names the HTML
files whose inline <script> JS no linter reads (a known gap, ADR 0010).
"""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from standard.config import Config
from standard.files import is_hand_written
from standard.model import Violation
from standard.node_kit import KitError, run_web_lint

# kind -> (file suffix, violation key prefix, fuse key, linter name)
KINDS = {
    "html": (".html", "html-validate:", "html:R8", "html-validate"),
    "css": (".css", "stylelint:", "css:R8", "stylelint"),
}
PREFIXES = tuple(spec[1] for spec in KINDS.values())
TIMEOUT = 900  # seconds per linter run, the first one includes the kit install
EXAMPLES = 3
SCOPE_NOTE = "HTML/CSS: R2 + R8 measured; R1/R3/R4 not applicable, no modules or functions in markup/styles (ADR 0010)"
# <script> with a body: no src=, and not a data block (JSON, import map, template)
INLINE_SCRIPT = re.compile(
    r"<script\b(?![^>]*\bsrc\s*=)(?![^>]*\btype\s*=\s*[\"']?(?:application/(?:ld\+)?json|importmap|text/template))[^>]*>",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class WebResult:
    """`unmeasured`: key prefixes of linters that did not run (their violations then hold the fuse)."""

    violations: tuple[Violation, ...] = ()
    unmeasured: frozenset[str] = frozenset()
    notes: tuple[str, ...] = ()


def lint_targets(root: Path, files: list[str], cfg: Config, suffix: str) -> list[str]:
    """Hand-written files with `suffix` the repo did not except from R8 as a whole."""
    globs = [e.path for e in cfg.exemptions if e.rule == "R8" and e.reason and e.path]
    return [
        rel
        for rel in files
        if rel.endswith(suffix)
        and is_hand_written(root, rel)
        and not any(PurePosixPath(rel).full_match(g) for g in globs)
    ]


def _line(item: dict[str, object]) -> int:
    line = item.get("line")
    return line if isinstance(line, int) else 0


def collect(kind: str, items: list[dict[str, object]]) -> list[Violation]:
    """Linter findings -> one R8 per (file, rule), value = number of findings, line and text of the first."""
    prefix, name = KINDS[kind][1], KINDS[kind][3]
    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for item in items:
        groups.setdefault((str(item.get("file", "")), str(item.get("rule") or "unknown")), []).append(item)
    found = []
    for (rel, rule), group in sorted(groups.items()):
        first = min(group, key=_line)
        text = f"{len(group)} {name} finding(s) {rule}, first: {first.get('message', '')}"
        found.append(Violation("R8", rel, _line(first), text, key=prefix + rule, value=len(group)))
    return found


def _fuse(kind: str, rels: list[str], reason: str) -> Violation:
    shown = ", ".join(rels[:EXAMPLES]) + (", ..." if len(rels) > EXAMPLES else "")
    msg = f"{len(rels)} {kind} file(s) not linted by {KINDS[kind][3]} ({shown}): {reason} (ADR 0010)"
    return Violation("UNMEASURED", "(repo)", 0, msg, key=KINDS[kind][2])


def inline_script_note(root: Path, rels: list[str]) -> tuple[str, ...]:
    """One line naming the HTML files whose inline <script> JS is linted by nothing (ADR 0010 gap)."""
    hits = [rel for rel in rels if INLINE_SCRIPT.search((root / rel).read_text(encoding="utf-8", errors="replace"))]
    if not hits:
        return ()
    shown = ", ".join(hits[:EXAMPLES]) + (", ..." if len(hits) > EXAMPLES else "")
    return (f"{len(hits)} HTML file(s) with inline <script> ({shown}): that JS is not linted, R3/R4/R8 (ADR 0010 gap)",)


def _measure(kind: str, root: Path, rels: list[str], run: bool) -> tuple[list[Violation], bool]:
    if not run:
        return [_fuse(kind, rels, "not run (--no-html-css)")], False
    try:
        return collect(kind, run_web_lint(kind, root, rels, TIMEOUT)), True
    except (KitError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return [_fuse(kind, rels, str(exc))], False


def measure_web(root: Path, files: list[str], cfg: Config, run: bool) -> WebResult:
    """Lint the repo's HTML and CSS; `run` False (`--no-html-css`) or a failure leaves a fuse per linter."""
    found: list[Violation] = []
    unmeasured: set[str] = set()
    notes: tuple[str, ...] = ()
    for kind, (suffix, prefix, _, _) in KINDS.items():
        rels = lint_targets(root, files, cfg, suffix)
        if not rels:
            continue
        notes = (SCOPE_NOTE,)
        violations, measured = _measure(kind, root, rels, run)
        found += violations
        if not measured:
            unmeasured.add(prefix)
    html = lint_targets(root, files, cfg, KINDS["html"][0])
    return WebResult(tuple(found), frozenset(unmeasured), notes + inline_script_note(root, html))


def adopted(root: Path, files: list[str], cfg: Config) -> dict[str, bool]:
    """`html`/`css` for `standard tools --json`: the CI step installs node when either is true."""
    return {kind: bool(lint_targets(root, files, cfg, spec[0])) for kind, spec in KINDS.items()}
