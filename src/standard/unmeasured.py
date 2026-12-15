"""UNMEASURED: code files whose R3/R4 (and R1 where it applies) no checker or shared tool measures (ADR 0006).

One finding per language for the whole repo; the baseline keys it by language without a count ratchet, so more files
of a baselined language stay green while a language that newly appears is an error.
"""

from pathlib import Path, PurePosixPath

from standard.config import Config
from standard.files import JS_EXT, is_generated_header, is_migration
from standard.model import Violation

RULE = "UNMEASURED"
WHERE = "(repo)"
EXAMPLES = 3
COVERS = ("R3", "R4")  # a file excepted from both is out of scope, as R1-R4 do not apply to it
LANGUAGES = {
    "kotlin": (".kt", ".kts"),
    "shell": (".sh", ".bash"),
    "csharp": (".cs",),
    "powershell": (".ps1", ".psm1"),
    "go": (".go",),
    "rust": (".rs",),
    "java": (".java",),
    "ruby": (".rb",),
    "php": (".php",),
    "c": (".c", ".h"),
    "cpp": (".cpp", ".hpp"),
    "swift": (".swift",),
    "lua": (".lua",),
    "perl": (".pl",),
    "scala": (".scala",),
    "dart": (".dart",),
}
JS = JS_EXT | {".svelte"}  # measured by the repo's ESLint inside a `[front] dirs` entry, else by the kit (ADR 0007)
# the shipped ESLint configs are the R3/R4 analysers themselves (R8 checks every synced copy), not code to analyse
ANALYSER_CONFIGS = frozenset({"eslint.standard.js", "eslint.standard.plain.js", "eslint.standard.ci.mjs"})


def _language(rel: str, front_dirs: tuple[str, ...]) -> str | None:
    path = PurePosixPath(rel)
    if path.suffix in JS:
        measured = path.name in ANALYSER_CONFIGS or any(rel.startswith(f.rstrip("/") + "/") for f in front_dirs)
        return None if measured else "js"
    return next((name for name, exts in LANGUAGES.items() if path.suffix in exts), None)


def _excepted(rel: str, cfg: Config) -> bool:
    rules = {e.rule for e in cfg.exemptions if e.reason and e.path and PurePosixPath(rel).full_match(e.path)}
    return set(COVERS) <= rules


def _hand_written(root: Path, rel: str) -> bool:
    with (root / rel).open(encoding="utf-8", errors="replace") as handle:
        first = handle.readline()
    return not is_generated_header(first) and not is_migration(rel)


def unmeasured_files(
    root: Path, files: list[str], cfg: Config, measured: frozenset[str] = frozenset()
) -> dict[str, list[str]]:
    """Language -> its tracked code files without an R3/R4 analyser (`measured`: files ESLint or detekt measured)."""
    out: dict[str, list[str]] = {}
    for rel in files:
        language = _language(rel, cfg.front_dirs)
        if language and rel not in measured and not _excepted(rel, cfg) and _hand_written(root, rel):
            out.setdefault(language, []).append(rel)
    return out


def plain_js(root: Path, files: list[str], cfg: Config) -> list[str]:
    """JS/TS/Svelte outside every [front] dirs entry: what the ESLint kit measures (ADR 0007)."""
    return unmeasured_files(root, files, cfg).get("js", [])


def check_unmeasured(
    root: Path,
    files: list[str],
    cfg: Config,
    measured: frozenset[str] = frozenset(),
    hints: dict[str, str] | None = None,
) -> list[Violation]:
    """One violation per language; `hints`: why an analyser did not run (ESLint without node, no detekt report)."""
    out = []
    for language, rels in sorted(unmeasured_files(root, files, cfg, measured).items()):
        shown = ", ".join(rels[:EXAMPLES]) + (", ..." if len(rels) > EXAMPLES else "")
        msg = f"{len(rels)} {language} file(s) with no R3/R4 analyser ({shown}); measure them or baseline (ADR 0006)"
        if hint := (hints or {}).get(language):
            msg += f"; {hint}"
        out.append(Violation(RULE, WHERE, 0, msg, key=language))
    return out


def debt_notes(found: list[Violation], errors: list[Violation]) -> tuple[str, ...]:
    """Baselined UNMEASURED languages stay visible on every run, so a green check is not silent about them."""
    return tuple(f"{RULE} {v.key} (baselined): {v.message}" for v in found if v.rule == RULE and v not in errors)
