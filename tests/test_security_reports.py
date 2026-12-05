import json
from pathlib import Path
from typing import Any

from standard.cli import main
from standard.security_gate import gate
from tests.test_security_gate import TODAY, osv_report

GITLEAKS_ONLY = ("gitleaks",)


def put(tmp_path: Path, name: str, data: object) -> None:
    (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")


def judge(tmp_path: Path, required: tuple[str, ...] = GITLEAKS_ONLY, ignore: str = "") -> list[str]:
    if not (tmp_path / "gitleaks.json").exists():
        put(tmp_path, "gitleaks.json", [])
    ignore_file = tmp_path / "ignore.toml"
    ignore_file.write_text(ignore, encoding="utf-8")
    return gate(tmp_path, ignore_file, TODAY, required)[0]


def trivy_report(severity: str | None, fixed: str) -> dict[str, Any]:
    vuln = {"VulnerabilityID": "CVE-9", "PkgName": "openssl", "InstalledVersion": "3.0", "Severity": severity}
    return {"SchemaVersion": 2, "Results": [{"Target": "image", "Vulnerabilities": [vuln | {"FixedVersion": fixed}]}]}


def test_reports_of_scanners_not_required_are_still_judged(tmp_path: Path, capsys: Any) -> None:
    """Defect: with the default `--require gitleaks` a fixable CRITICAL in osv/trivy reports goes green (P1-1)."""
    put(tmp_path, "osv.json", osv_report("9.8", fixed=True))
    put(tmp_path, "trivy-1.json", trivy_report("CRITICAL", "3.1"))
    put(tmp_path, "gitleaks.json", [])
    put(tmp_path, "notes.json", {})
    assert main(["security-gate", "--root", str(tmp_path), "--reports", "."]) == 1
    out = capsys.readouterr().out
    assert "GHSA-1 in lib 1.0" in out and "CVE-9 in openssl" in out
    assert "reports read: gitleaks.json, osv.json, trivy-1.json\n" in out  # notes.json was never parsed


def test_report_of_the_wrong_shape_is_invalid(tmp_path: Path) -> None:
    """Defect: `gitleaks.json` = `{}` or an osv/trivy report without its results key counts as zero findings."""
    shapes: tuple[tuple[str, object], ...] = (
        ("gitleaks.json", {}),
        ("osv.json", []),
        ("osv.json", {"x": 1}),
        ("trivy.json", []),
        ("trivy.json", {}),
    )
    for name, data in shapes:
        for old in tmp_path.glob("*.json"):
            old.unlink()
        put(tmp_path, name, data)
        assert any(f"{name} is not a valid" in p for p in judge(tmp_path)), (name, data)


def test_cvss_threshold_is_seven(tmp_path: Path) -> None:
    """Defect: the HIGH boundary drifts (7.0 passes or 6.9 fails)."""
    put(tmp_path, "osv.json", osv_report("6.9", fixed=True))
    assert judge(tmp_path) == []
    put(tmp_path, "osv.json", osv_report("7.0", fixed=True))
    assert len(judge(tmp_path)) == 1


def test_unknown_severity_counts_as_high_and_malware_always_fails(tmp_path: Path) -> None:
    """Defect: an advisory without a numeric CVSS (only a label, none at all, MAL-* malware) is silently ignored."""
    for score in ("", "HIGH", "n/a"):
        put(tmp_path, "osv.json", osv_report(score, fixed=True))
        assert len(judge(tmp_path)) == 1, score
    put(tmp_path, "osv.json", osv_report("LOW", fixed=True))
    assert judge(tmp_path) == []
    malware = json.loads(json.dumps(osv_report("", fixed=False)).replace("GHSA-1", "MAL-2026-1"))
    put(tmp_path, "osv.json", malware)
    assert judge(tmp_path) == ["MAL-2026-1 in lib 1.0 (uv.lock): malicious package, remove it"]


def test_trivy_fails_only_on_fixable_high(tmp_path: Path) -> None:
    """Defect: the trivy parser drops findings (image scan is decoration) or fails on unfixable/MEDIUM ones."""
    put(tmp_path, "trivy-1.json", trivy_report("HIGH", "3.1"))
    assert judge(tmp_path) == ["CVE-9 in openssl 3.0 (fix 3.1)"]
    put(tmp_path, "trivy-1.json", trivy_report("HIGH", ""))
    assert judge(tmp_path) == []
    put(tmp_path, "trivy-1.json", trivy_report("MEDIUM", "3.1"))
    assert judge(tmp_path) == []


def test_trivy_severity_outside_the_known_labels_counts_as_unknown(tmp_path: Path) -> None:
    """Defect: a fixable trivy finding with `Severity` null, lower-case or a new label passes the gate."""
    for severity in (None, "critical", "SEVERE"):
        put(tmp_path, "trivy-1.json", trivy_report(severity, "3.1"))
        assert judge(tmp_path) == ["CVE-9 in openssl 3.0 (fix 3.1)"], severity
    put(tmp_path, "trivy-1.json", trivy_report("medium", "3.1"))
    assert judge(tmp_path) == []


def test_malware_cannot_be_ignored(tmp_path: Path) -> None:
    """Defect: a timed ignore entry hides a malicious package (MAL-*), which must always fail (ADR 0001)."""
    malware = json.loads(json.dumps(osv_report("", fixed=False)).replace("GHSA-1", "MAL-2026-1"))
    put(tmp_path, "osv.json", malware)
    ignore = '[[ignore]]\nid = "MAL-2026-1"\nreason = "looks fine"\ntask = "T-1"\nexpires = "2099-01-01"\n'
    assert judge(tmp_path, ignore=ignore) == ["MAL-2026-1 in lib 1.0 (uv.lock): malicious package, remove it"]


def test_fix_is_found_despite_package_name_spelling(tmp_path: Path) -> None:
    """Defect: `ruamel-yaml` in the lockfile vs `ruamel.yaml` in the advisory hides a fixable HIGH."""
    report = osv_report("9.8", fixed=True)
    report["results"][0]["packages"][0]["package"]["name"] = "Ruamel-Yaml"
    report["results"][0]["packages"][0]["vulnerabilities"][0]["affected"][0]["package"]["name"] = "ruamel.yaml"
    put(tmp_path, "osv.json", report)
    assert len(judge(tmp_path)) == 1


def test_broken_ignore_file_is_a_readable_problem(tmp_path: Path) -> None:
    """Defect: a TOML typo in security-ignore.toml crashes the gate with a traceback instead of saying what is wrong."""
    for text in ("[[ignore]\nid = 1", "ignore = 3", "ignore = [1]"):
        problems = judge(tmp_path, ignore=text)
        assert len(problems) == 1 and problems[0].startswith("security-ignore.toml: "), text
