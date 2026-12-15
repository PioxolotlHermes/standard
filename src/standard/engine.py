"""Runs every rule and applies exceptions, the baseline and the diff guard."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from standard import baseline
from standard.config import Config, load_config
from standard.defect_rule import check_defects
from standard.diff_guard import check_diff
from standard.drift import check_drift
from standard.files import CODE_EXT, SIZED_EXT, Source, list_files, load_sources, parse_python, shell_scripts
from standard.js_measure import RULES, JsResult, measure_js
from standard.kotlin_measure import measure_kotlin
from standard.md_rule import check_external, check_markdown
from standard.model import Key, Report, Violation
from standard.overrides import missing_adrs
from standard.r1_imports import check_imports
from standard.shell_measure import PREFIX, R3_R4_HINT, measure_shell
from standard.size_rules import check_file_sizes, check_function_sizes
from standard.text_rule import check_polish
from standard.unmeasured import LANGUAGES, check_unmeasured, debt_notes, plain_js
from standard.web_measure import measure_web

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


JS_RULES = frozenset(RULES.values())
KOTLIN_EXT = LANGUAGES["kotlin"]


def _kotlin_entry(key: Key) -> bool:
    """Baseline debt the detekt report measures: R3/R4 of Kotlin functions and ktlint counts (ADR 0008)."""
    rule, path, entry = key
    return path.endswith(KOTLIN_EXT) and (rule in JS_RULES or (rule == "R8" and entry.startswith("ktlint:")))


def _shell_entry(key: Key) -> bool:
    """Baseline debt shellcheck measures: R8 counts per (file, SC code), ADR 0009."""
    return key[0] == "R8" and key[2].startswith(PREFIX)


@dataclass(frozen=True)
class Analysis:
    """Violations after exceptions (before the baseline), R2 marker lines, the plain JS the kit did not measure,
    whether Kotlin (no detekt report) or shell (shellcheck did not run) went unmeasured, the R8 key prefixes of the
    HTML/CSS linters that did not run (ADR 0010) and the HTML/CSS scope notes."""

    found: list[Violation]
    markers: tuple[str, ...]
    unmeasured_js: frozenset[str]
    unmeasured_kotlin: bool = False
    unmeasured_shell: bool = False
    unmeasured_web: frozenset[str] = frozenset()
    notes: tuple[str, ...] = ()

    def _unmeasured(self, key: Key) -> bool:
        if key[0] in JS_RULES and key[1] in self.unmeasured_js:
            return True
        if key[0] == "R8" and key[2].startswith(tuple(self.unmeasured_web)):
            return True
        return (self.unmeasured_kotlin and _kotlin_entry(key)) or (self.unmeasured_shell and _shell_entry(key))

    def held(self, known: dict[Key, int]) -> dict[Key, int]:
        """Baseline entries this run did not measure (JS: no node or a parse error; Kotlin: no detekt report; shell,
        HTML, CSS: the linter did not run): kept, neither checked nor stale."""
        return {k: v for k, v in known.items() if self._unmeasured(k)}


@dataclass(frozen=True)
class Tools:
    """External linters the run starts: the ESLint kit (ADR 0007), shellcheck (ADR 0009) and html-validate + stylelint
    from the node kit (ADR 0010), all CLI defaults."""

    eslint: bool = False
    shellcheck: bool = False
    html_css: bool = False


def analyze(root: Path, cfg: Config, name: str = CONFIG_FILE, tools: Tools | None = None) -> Analysis:
    """`tools`: which external linters run (all off by default, all on in the CLI); a linter that does not run leaves
    its files UNMEASURED (ESLint ADR 0007, shellcheck ADR 0009, html-validate/stylelint ADR 0010)."""
    tools = tools or Tools()
    files = list_files(root)
    js = measure_js(root, files, cfg) if tools.eslint else JsResult()
    kotlin = measure_kotlin(root)
    shell = measure_shell(root, files, cfg, tools.shellcheck)
    web = measure_web(root, files, cfg, tools.html_css)
    kotlin_files = frozenset(f for f in files if f.endswith(KOTLIN_EXT)) if kotlin.measured else frozenset()
    bare_shell = frozenset(f for f in shell_scripts(root, files) if not PurePosixPath(f).suffix)
    sized = load_sources(root, files, cfg.tests, SIZED_EXT, bare_shell)  # R2 only; other rules read CODE_EXT
    sources = [s for s in sized if s.suffix in CODE_EXT]
    hints = {"js": js.hint, "kotlin": kotlin.hint}
    found = (
        check_imports(sources, cfg)
        + check_file_sizes(sized, cfg.limits)
        + check_function_sizes(sources, cfg.limits)
        + check_polish(sources, cfg.texts)
        + check_defects(sources)
        + check_drift(root, files, cfg)
        + check_markdown(root, files, cfg)
        + list(js.violations)
        + list(kotlin.violations)
        + list(shell.violations)
        + list(web.violations)
        + check_unmeasured(root, files, cfg, js.measured | kotlin_files, hints | {"shell": R3_R4_HINT})
        + config_problems(root, cfg, name)
        + syntax_problems(sources)
    )
    skipped = frozenset(plain_js(root, files, cfg)) - js.measured
    kept = [v for v in found if not _suppressed(v, cfg)]
    unmeasured = (not kotlin.measured, not shell.measured, web.unmeasured)
    return Analysis(kept, marker_notes(sized), skipped, *unmeasured, web.notes)


@dataclass(frozen=True)
class Online:
    """R11 online URL check (never baselined; meant for a nightly cron, not per-push CI) and its cache dir."""

    external: bool = False
    cache: Path | None = None


def run_check(
    root: Path,
    config_path: Path | None = None,
    base: str | None = None,
    online_check: Online = Online(),
    tools: Tools = Tools(),
) -> Report:
    """`tools`: which external linters run; without one its files stay UNMEASURED."""
    config_path = config_path or root / CONFIG_FILE
    cfg = load_config(config_path)
    result = analyze(root, cfg, config_path.name, tools)
    found, markers = result.found, result.markers
    known = baseline.load(root)
    held = result.held(known)
    errors, debt = baseline.apply(found, {k: v for k, v in known.items() if k not in held})
    online: tuple[str, ...] = ()
    if online_check.external:
        dead, online = check_external(root, list_files(root), cfg, online_check.cache)
        errors += [v for v in dead if not _suppressed(v, cfg)]
    if base:
        inside = config_path.resolve().is_relative_to(root.resolve())
        rel = config_path.resolve().relative_to(root.resolve()).as_posix() if inside else None
        errors += check_diff(root, base, rel)
    errors.sort(key=lambda v: (v.rule, v.path, v.line))
    notes = tuple(item.describe() for item in cfg.overrides) + markers + result.notes + debt_notes(found, errors)
    retired: tuple[str, ...] = (baseline.RETIRED_NOTE,) if baseline.has_retired(root) else ()
    if held:
        retired += (f"{len(held)} baseline entr(ies) not measured this run kept unchecked (ADR 0007-0010)",)
    return Report(errors, debt, notes, cfg.warnings + retired + online)
