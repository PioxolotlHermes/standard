"""`standard security-gate`: decide from scanner reports (osv-scanner, gitleaks, trivy) whether the pipeline fails.

Fails on: a HIGH/CRITICAL vulnerability that has a fix available (no numeric CVSS = treated as HIGH), a known malicious
package (MAL-*), any leaked secret, a report that is not valid, an invalid or expired entry in the reviewed ignore file
(`security_ignore.py`). Every known report in the directory is judged; `required` only says which scanners must have
left one. R10 (ADR 0004).
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from standard.security_ignore import IGNORE_FILE, Ignores, load_ignores

__all__ = ["IGNORE_FILE", "gate"]

HIGH = 7.0  # CVSS: HIGH starts at 7.0
LEVELS = {"HIGH", "CRITICAL", "UNKNOWN"}  # trivy labels; UNKNOWN = no score, treated as HIGH
TRIVY_LABELS = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}  # anything else (null, a new label) is UNKNOWN
LABELS = {"CRITICAL": 9.0, "HIGH": 7.0, "MODERATE": 4.0, "MEDIUM": 4.0, "LOW": 0.1, "NONE": 0.0}
MALWARE = "MAL-"  # OSV ids of malicious packages: no CVSS, no fixed version, always fail


@dataclass(frozen=True)
class Finding:
    ids: frozenset[str]  # advisory id plus aliases (CVE, GHSA) or a gitleaks fingerprint
    text: str
    secret: bool = False  # only a secret can be ignored permanently as a verified false positive
    malware: bool = False  # a malicious package can never be ignored (ADR 0001)


class InvalidReportError(ValueError):
    """The report does not have the shape of its scanner's JSON output."""


def _score(value: object) -> float | None:
    """CVSS score of an osv group; a severity label maps to its band; None = unknown."""
    text = str(value or "").strip()
    try:
        return float(text)
    except ValueError:
        return LABELS.get(text.upper())


def _norm(name: object) -> str:
    """Package name as compared across lockfile and advisory (PEP 503: case and `-_.` runs do not matter)."""
    return re.sub(r"[-_.]+", "-", str(name)).lower()


def _has_fix(vulns: list[dict[str, Any]], package: str) -> bool:
    for vuln in vulns:
        for affected in vuln.get("affected", []):
            if _norm(affected.get("package", {}).get("name")) != _norm(package):
                continue
            events = [event for rng in affected.get("ranges", []) for event in rng.get("events", [])]
            if any("fixed" in event for event in events):
                return True
    return False


def _osv_group(group: dict[str, Any], vulns: list[dict[str, Any]], name: str, where: str) -> Finding | None:
    ids = frozenset(group.get("ids", [])) | frozenset(group.get("aliases", []))
    label = f"{sorted(group['ids'])[0]} in {where}"
    if any(ident.startswith(MALWARE) for ident in ids):
        return Finding(ids, f"{label}: malicious package, remove it", malware=True)
    score = _score(group.get("max_severity"))
    if (score is None or score >= HIGH) and _has_fix(vulns, name):
        return Finding(ids, label + (" (no CVSS score: treated as HIGH)" if score is None else ""))
    return None


def osv_findings(data: Any) -> list[Finding]:
    """HIGH/CRITICAL (CVSS >= 7 or unknown) vulnerability groups with a `fixed` version, and malware, per package."""
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise InvalidReportError("expected an object with a `results` list")
    out = []
    for result in data["results"]:
        for pkg in result.get("packages", []):
            name = pkg["package"]["name"]
            by_id = {v["id"]: v for v in pkg.get("vulnerabilities", [])}
            where = f"{name} {pkg['package']['version']} ({result['source']['path']})"
            for group in pkg.get("groups", []):
                vulns = [by_id[i] for i in group.get("ids", []) if i in by_id]
                finding = _osv_group(group, vulns, name, where)
                out += [finding] if finding else []
    return out


def trivy_findings(data: Any) -> list[Finding]:
    if not isinstance(data, dict) or "SchemaVersion" not in data:
        raise InvalidReportError("expected a trivy JSON object with SchemaVersion")
    out = []
    for result in data.get("Results") or []:
        for vuln in result.get("Vulnerabilities") or []:
            label = str(vuln.get("Severity") or "").upper()
            if (label if label in TRIVY_LABELS else "UNKNOWN") in LEVELS and vuln.get("FixedVersion"):
                text = f"{vuln['VulnerabilityID']} in {vuln['PkgName']} {vuln.get('InstalledVersion', '')}"
                out.append(Finding(frozenset({vuln["VulnerabilityID"]}), f"{text} (fix {vuln['FixedVersion']})"))
    return out


def gitleaks_findings(data: Any) -> list[Finding]:
    """Every leak counts; its id for the ignore file is the gitleaks fingerprint."""
    if not isinstance(data, list):
        raise InvalidReportError("expected a list of leaks")
    return [
        Finding(
            frozenset({str(leak.get("Fingerprint", ""))}),
            f"secret {leak.get('RuleID')} at {leak.get('File')}:{leak.get('StartLine')}",
            secret=True,
        )
        for leak in data
    ]


PARSERS: dict[str, Callable[[Any], list[Finding]]] = {
    "osv": osv_findings,
    "trivy": trivy_findings,
    "gitleaks": gitleaks_findings,
}


@dataclass
class Collected:
    findings: list[Finding]
    problems: list[str]
    read: list[str]  # report files actually parsed


def collect(reports: Path, required: tuple[str, ...]) -> Collected:
    """Findings from every osv*/gitleaks*/trivy*.json in `reports`; a required scanner without a report is a problem."""
    out = Collected([], [f"unknown scanner {tool!r} in --require" for tool in required if tool not in PARSERS], [])
    for tool, parse in PARSERS.items():
        paths = sorted(reports.glob(f"{tool}*.json"))
        if not paths and tool in required:
            out.problems.append(f"no {tool} report in {reports}: the scanner did not run to the end")
        for path in paths:
            try:
                out.findings += parse(json.loads(path.read_text(encoding="utf-8")))
            except ValueError, KeyError, TypeError, AttributeError:
                out.problems.append(f"{path.name} is not a valid {tool} report")
            else:
                out.read.append(path.name)
    return out


def _hidden(finding: Finding, ignores: Ignores) -> bool:
    if finding.malware:
        return False
    return bool(finding.ids & ignores.timed.keys()) or (finding.secret and bool(finding.ids & ignores.permanent.keys()))


def gate(reports: Path, ignore_file: Path, today: date, required: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """Problems that must fail the pipeline (empty list = green) and the report files that were read."""
    ignored, problems = load_ignores(ignore_file, today)
    got = collect(reports, required)
    return problems + got.problems + [f.text for f in got.findings if not _hidden(f, ignored)], sorted(got.read)
