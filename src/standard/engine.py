"""Runs every rule and applies exceptions, the baseline and the diff guard."""

from pathlib import Path, PurePosixPath

from standard import baseline
from standard.config import Config, load_config
from standard.defect_rule import check_defects
from standard.diff_guard import check_diff
from standard.drift import check_drift
from standard.files import CODE_EXT, SIZED_EXT, Source, list_files, load_sources, parse_python
from standard.md_rule import check_external, check_markdown
from standard.model import Report, Violation
from standard.overrides import missing_adrs
from standard.r1_imports import check_imports
from standard.size_rules import check_file_sizes, check_function_sizes
from standard.text_rule import check_polish
from standard.unmeasured import check_unmeasured, debt_notes

CONFIG_FILE = "standard.toml"
UNSUPPRESSIBLE = frozenset({"CONFIG", "PARSE"})  # a broken config or an unparsable file means rules did not run


def config_problems(root: Path, cfg: Config, name: str) -> list[Violation]:
    out = []
    for module, adr in cfg.core:
        if not adr or not (root / adr).exists():
            out.append(
                Violation(
                    "CONFIG", name, 0, f"core module {module} needs an existing ADR (adr = ...)", baselinable=False
                )
            )
    for item in cfg.exemptions:
        if not (item.rule and item.path and item.reason):
            msg = f"exception {item.rule or '?'} {item.path or '?'} needs rule, path and reason (it suppresses nothing)"
            out.append(Violation("CONFIG", name, 0, msg, baselinable=False))
    for ovr in missing_adrs(root, cfg.overrides):
        msg = f"override {ovr.rule} {ovr.key} needs an existing ADR with the owner's decision (adr = {ovr.adr!r})"
        out.append(Violation("CONFIG", name, 0, msg, baselinable=False))
    return out


def _suppressed(violation: Violation, cfg: Config) -> bool:
    if violation.rule in UNSUPPRESSIBLE:
        return False
    for item in cfg.exemptions:
        if (
            item.reason
            and item.path
            and item.rule == violation.rule
            and (PurePosixPath(violation.path).full_match(item.path) or (violation.key and violation.key == item.path))
        ):
            return True
    return False


def syntax_problems(sources: list[Source]) -> list[Violation]:
    """A Python file that does not parse would silently skip R1/R3/R6."""
    msg = "python file does not parse: R1/R3/R6 cannot check it"
    return [
        Violation("PARSE", s.rel, 0, msg, baselinable=False)
        for s in sources
        if s.suffix == ".py" and not parse_python(s)
    ]


def marker_notes(sources: list[Source]) -> tuple[str, ...]:
    """One visible line per file with an R2 marker (printed on every run, like active overrides)."""
    return tuple(f"R2 marker {s.rel}:{s.marker[0]} {s.marker[1] or '(no reason)'}" for s in sources if s.marker)


def analyze(root: Path, cfg: Config, name: str = CONFIG_FILE) -> tuple[list[Violation], tuple[str, ...]]:
    """All violations after exceptions (before the baseline), plus the R2 marker lines."""
    files = list_files(root)
    sized = load_sources(root, files, cfg.tests, SIZED_EXT)  # R2 only; every other rule reads CODE_EXT files
    sources = [s for s in sized if s.suffix in CODE_EXT]
    found = (
        check_imports(sources, cfg)
        + check_file_sizes(sized, cfg.limits)
        + check_function_sizes(sources, cfg.limits)
        + check_polish(sources, cfg.texts)
        + check_defects(sources)
        + check_drift(root, files, cfg)
        + check_markdown(root, files, cfg)
        + check_unmeasured(root, files, cfg)
        + config_problems(root, cfg, name)
        + syntax_problems(sources)
    )
    return [v for v in found if not _suppressed(v, cfg)], marker_notes(sized)


def run_check(
    root: Path,
    config_path: Path | None = None,
    base: str | None = None,
    external: bool = False,
    cache: Path | None = None,
) -> Report:
    """`external` adds the R11 online URL check (never baselined; meant for a nightly cron, not per-push CI)."""
    config_path = config_path or root / CONFIG_FILE
    cfg = load_config(config_path)
    found, markers = analyze(root, cfg, config_path.name)
    errors, debt = baseline.apply(found, baseline.load(root))
    online: tuple[str, ...] = ()
    if external:
        dead, online = check_external(root, list_files(root), cfg, cache)
        errors += [v for v in dead if not _suppressed(v, cfg)]
    if base:
        inside = config_path.resolve().is_relative_to(root.resolve())
        rel = config_path.resolve().relative_to(root.resolve()).as_posix() if inside else None
        errors += check_diff(root, base, rel)
    errors.sort(key=lambda v: (v.rule, v.path, v.line))
    notes = tuple(item.describe() for item in cfg.overrides) + markers + debt_notes(found, errors)
    retired = (baseline.RETIRED_NOTE,) if baseline.has_retired(root) else ()
    return Report(errors, debt, notes, cfg.warnings + retired + online)
