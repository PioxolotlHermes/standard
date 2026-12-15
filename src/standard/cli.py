"""Command line entry point: `standard check | baseline | ...`."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from standard import baseline
from standard.config import ConfigError, load_config
from standard.engine import CONFIG_FILE, Online, Tools, analyze, run_check
from standard.files import list_files
from standard.init_repo import init_repo
from standard.md_rule import fix_markdown
from standard.model import Violation
from standard.node_kit import KitError
from standard.security_gate import IGNORE_FILE, gate
from standard.sync import sync
from standard.tools import repo_adoption
from standard.unmeasured import plain_js
from standard.web_measure import adopted as web_adoption

NO_ESLINT = "do not run the ESLint kit: JS/TS/Svelte outside [front] dirs stays UNMEASURED (ADR 0007)"
NO_SHELLCHECK = "do not run shellcheck: shell scripts stay UNMEASURED for R8 (ADR 0009)"
NO_HTML_CSS = "do not run html-validate/stylelint: HTML/CSS files stay UNMEASURED for R8 (ADR 0010)"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="standard", description="PioxolotlHermes code standard checker")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="create standard.toml, an empty baseline and synced configs")
    init.add_argument("--root", type=Path, default=Path.cwd())
    init.add_argument("--package", action="append", default=[], help="code root, repeatable (default: detect src/*)")
    init.add_argument("--front", action="append", default=[], help="front dir with package.json, repeatable")
    for name in ("check", "baseline", "sync", "tools"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--root", type=Path, default=Path.cwd())
        cmd.add_argument("--config", type=Path, default=None, help=f"default: <root>/{CONFIG_FILE}")
        if name in ("check", "baseline"):
            cmd.add_argument("--no-eslint", action="store_true", help=NO_ESLINT)
            cmd.add_argument("--no-shellcheck", action="store_true", help=NO_SHELLCHECK)
            cmd.add_argument("--no-html-css", action="store_true", help=NO_HTML_CSS)
        if name == "check":
            cmd.add_argument("--base", default=None, help="git ref for the R7 diff guard (skipped when absent)")
            cmd.add_argument("--external", action="store_true", help="R11: also check http(s) URLs (nightly cron)")
            cmd.add_argument("--cache", type=Path, default=None, help="--external cache (default ~/.cache/...)")
        elif name == "baseline":
            cmd.add_argument("--shrink", action="store_true", help="drop paid-off entries, never add")
        elif name == "tools":
            cmd.add_argument("--json", action="store_true", help="print the adoption flags as JSON")
    fix = sub.add_parser("fix", help="apply safe automatic fixes (R11: whitespace, final newline, blank lines)")
    fix.add_argument("--root", type=Path, default=Path.cwd())
    fix.add_argument("--config", type=Path, default=None, help=f"default: <root>/{CONFIG_FILE}")
    fix.add_argument("--rule", choices=["R11"], default="R11", help="rule to fix (only R11 has safe fixes)")
    scan = sub.add_parser("security-gate", help="fail on HIGH/CRITICAL fixable vulnerabilities and leaked secrets")
    scan.add_argument("--root", type=Path, default=Path.cwd())
    scan.add_argument("--reports", type=Path, default=Path(".security"), help="dir with osv*/gitleaks*/trivy*.json")
    scan.add_argument(
        "--require",
        default="gitleaks",
        help="comma list of scanners that must have a report; every report present is judged anyway",
    )
    scan.add_argument("--ignore-file", type=Path, default=None, help=f"default: <root>/{IGNORE_FILE}")
    return parser


def _security_gate(args: argparse.Namespace) -> int:
    ignore = args.ignore_file or args.root / IGNORE_FILE
    required = tuple(name for name in args.require.split(",") if name)
    problems, read = gate(args.root / args.reports, ignore, date.today(), required)
    print("reports read: " + (", ".join(read) or "none"))
    for problem in problems:
        print(f"SECURITY {problem}")
    print(f"{len(problems)} security problem(s)")
    return 1 if problems else 0


def _linters(args: argparse.Namespace) -> Tools:
    return Tools(eslint=not args.no_eslint, shellcheck=not args.no_shellcheck, html_css=not args.no_html_css)


def _check(args: argparse.Namespace) -> int:
    online = Online(args.external, args.cache)
    report = run_check(args.root, args.config, args.base, online, _linters(args))
    for violation in report.errors:
        print(violation.format())
    for line in report.notes:
        print(line)
    for line in report.warnings:
        print(f"WARNING {line}")
    print(f"baseline debt: {report.debt} violation group(s) still listed")
    print(f"{len(report.errors)} error(s)")
    return 1 if report.errors else 0


def _baseline(args: argparse.Namespace) -> int:
    config_path = args.config or args.root / CONFIG_FILE
    cfg = load_config(config_path)
    result = analyze(args.root, cfg, config_path.name, _linters(args))
    violations: list[Violation] = result.found
    current = baseline.totals(violations)
    known = baseline.load(args.root)
    # debt not measured this run (JS without node, Kotlin without report, shell/HTML/CSS without its linter): keep it
    entries = (baseline.shrink(current, known) if args.shrink else current) | result.held(known)
    baseline.write(args.root, entries)
    print(f"baseline: {len(entries)} entr{'y' if len(entries) == 1 else 'ies'} written")
    return 0


def _sync(args: argparse.Namespace) -> int:
    cfg = load_config(args.config or args.root / CONFIG_FILE)
    changed = sync(args.root, list_files(args.root), cfg)
    print("synced: " + (", ".join(changed) if changed else "already up to date"))
    return 0


def _tools(args: argparse.Namespace) -> int:
    cfg = load_config(args.config or args.root / CONFIG_FILE)
    # eslint: JS/TS/Svelte outside [front] dirs; html/css: files html-validate/stylelint lint. Any of the three: the CI
    # step installs node for the node kit (ADR 0007, 0010)
    files = list_files(args.root)
    adopted = repo_adoption(args.root, cfg.format) | {"eslint": bool(plain_js(args.root, files, cfg))}
    adopted |= web_adoption(args.root, files, cfg)
    print(
        json.dumps(adopted)
        if args.json
        else "\n".join(f"{tool}: {'yes' if on else 'no'}" for tool, on in adopted.items())
    )
    return 0


def _fix(args: argparse.Namespace) -> int:
    cfg = load_config(args.config or args.root / CONFIG_FILE)
    changed = fix_markdown(args.root, list_files(args.root), cfg)
    print("fixed: " + (", ".join(changed) if changed else "nothing to fix"))
    return 0


def _init(args: argparse.Namespace) -> int:
    written = init_repo(args.root, args.package, args.front)
    print("created: " + ", ".join(written))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    handlers = {
        "check": _check,
        "baseline": _baseline,
        "sync": _sync,
        "init": _init,
        "tools": _tools,
        "fix": _fix,
        "security-gate": _security_gate,
    }
    try:
        return handlers[args.command](args)
    except (ConfigError, KitError) as exc:
        print(f"standard: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
