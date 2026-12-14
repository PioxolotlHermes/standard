import json
from pathlib import Path

import pytest

from standard import md_external as ext
from standard.cli import main
from standard.engine import Online, run_check
from tests.helpers import write_repo

# Polish letters as escapes: test code stays English (R5).
ZAZOLC = "Za\u017c\u00f3\u0142\u0107 g\u0119\u015bl\u0105 ja\u017a\u0144"
ZAZOLC_SLUG = "za\u017c\u00f3\u0142\u0107-g\u0119\u015bl\u0105-ja\u017a\u0144"


def r11(root: Path) -> set[str]:
    """`path key` for every R11 error."""
    return {f"{v.path} {v.key}" for v in run_check(root).errors if v.rule == "R11"}


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("# T\n\nText.\n\n## A\n\n### B\n", set()),
        ("# T\n\n### Jump\n", {"heading-increment"}),
        ("# T\n\n# Second\n", {"heading-single-h1"}),
        ("## Not H1 first\n", {"heading-first"}),
        ("---\ntitle: T\n---\n\n## Section\n", set()),
        ("No headings at all, a fragment.\n", set()),
        ("# T\nText under the heading.\n", {"blank-around-heading"}),
        ("# T\n\nText\n```py\nx = 1\n```\n", {"blank-around-fence"}),
        ("# T\n\n```py\nx = 1\n", {"fence-unclosed"}),
        ("# T\n\nSteps:\n- one\n- two\n", {"blank-before-list"}),
        ("# T\n\nIn the year\n2024. it rained\n", set()),  # not a list: ordered items interrupt only from 1
        ("# T\n\n- item\n  lazy continuation\n- next\n", set()),
        ("# T\n\nTrailing \n", {"trailing-whitespace"}),
        ("# T\n\nHard break  \nnext line\n", set()),
        ("# T\n\nNo newline", {"final-newline"}),
        ("Title\n=====\n\nSub\n---\n\nText.\n", set()),
        ("# T\n\n#hashtag is not a heading\n", set()),
        ("# T\n\n```md\n# not a heading\n## also not\n[x](missing.md)\n```\n", set()),
        ("# T\n\n<!--\n# commented out\n-->\n", set()),
    ],
)
def test_structure(tmp_path: Path, text: str, keys: set[str]) -> None:
    """Defect: a broken markdown structure passes, or valid constructs (setext, code, comments) are flagged."""
    root = write_repo(tmp_path, {"doc.md": text})
    assert r11(root) == {f"doc.md {k}" for k in keys}


def test_links_and_anchors(tmp_path: Path) -> None:
    """Defect: a dead relative link or anchor passes, or a valid one (Polish slug, other file, dir) is flagged."""
    doc = (
        f"# Doc\n\n## {ZAZOLC}\n\n## Setup `uv` & run!\n\n"
        f"[ok](#{ZAZOLC_SLUG}) [ok2](#setup-uv--run) [ok3](other.md#second) [dir](sub/) [ext](https://x.invalid/a)\n"
        "[up](../outside.md) [mail](mailto:a@b.c) [code `x`](other.md)\n"
    )
    root = write_repo(tmp_path, {"doc.md": doc, "other.md": "# Other\n\n## Second\n", "sub/a.txt": "x\n"})
    assert r11(root) == set()
    bad = "# Bad\n\n[gone](nope.md) [anchor](other.md#missing) [self](#nothing)\n"
    (root / "bad.md").write_text(bad, encoding="utf-8")
    assert r11(root) == {"bad.md link-file", "bad.md link-anchor"}
    report = [v for v in run_check(root).errors if v.key == "link-anchor"]
    assert report[0].value == 2
    (root / "bad.md").write_text("# Bad\n\n[folded](doc.md#zazolc-gesla-jazn)\n", encoding="utf-8")
    report = [v for v in run_check(root).errors if v.key == "link-anchor"]
    assert ZAZOLC_SLUG in report[0].message  # the hint names the anchor GitHub generates


@pytest.mark.parametrize(
    ("front", "bad"),
    [
        ('title: "A: b"\ntags: [a, b]\nurl: https://x.pl/a\ntime: 12:30\n', False),
        ("nested:\n  a: 1\n  b: 2\nother:\n  a: 3\nlist:\n  - k: 1\n    v: 2\n  - k: 3\n", False),
        ("text: |\n  line one\n  a: b: c inside a block is fine\ndone: true\n", False),
        ("long: plain value\n  continued on the next line\n", False),
        ("title: A: b\n", True),
        ('title: "unclosed\n', True),
        ("a: 1\na: 2\n", True),
        ("nested:\n  a: 1\n  a: 2\n", True),
        ("a:\n\tb: 1\n", True),
        ("tags: [a, b\n", True),
        ("just text, no key\n", True),
        ("project: -\n", True),
    ],
)
def test_frontmatter_yaml(tmp_path: Path, front: str, bad: bool) -> None:
    """Defect: frontmatter that YAML rejects (or with duplicate keys) passes, or valid YAML is flagged."""
    root = write_repo(tmp_path, {"doc.md": f"---\n{front}---\n\n# T\n"})
    assert (r11(root) == {"doc.md frontmatter"}) is bad


def test_frontmatter_unclosed_and_schema(tmp_path: Path) -> None:
    """Defect: an unterminated frontmatter or a note missing a required key (per-glob schema) passes."""
    config = (
        '[package]\nroots = ["src"]\n\n[[markdown.frontmatter]]\nglob = "notes/**/*.md"\nrequired = ["title", "tags"]\n'
    )
    files = {
        "open.md": "---\ntitle: T\n\n# T\n",
        "notes/a/ok.md": "---\ntitle: T\ntags: [x]\n---\n\n# T\n",
        "notes/a/bad.md": "---\ntitle: T\n---\n\n# T\n",
        "notes/none.md": "# T\n",
        "other.md": "# T\n",
    }
    root = write_repo(tmp_path, files, config)
    assert r11(root) == {"open.md frontmatter", "notes/a/bad.md frontmatter", "notes/none.md frontmatter"}


def test_skipped_files(tmp_path: Path) -> None:
    """Defect: generated, vendored, configured-skip or gitignored markdown is linted (unfixable noise)."""
    config = '[package]\nroots = ["src"]\n\n[markdown]\nskip = ["CHANGELOG.md"]\n'
    bad = "## no h1\nbody   \n"
    files = {
        "CHANGELOG.md": bad,
        "gen.md": "<!-- generated by tool, do not edit -->\n" + bad,
        "export.md": "---\nid: T-1\n---\n<!-- generowane z home - nie edytowa\u0107 -->\n" + bad,
        "vendor/x/README.md": bad,
        "tests/fixtures/repo/README.md": bad,
        "node_modules/p/README.md": bad,
        "kept.md": bad,
    }
    root = write_repo(tmp_path, files, config)
    assert {e.split()[0] for e in r11(root)} == {"kept.md"}


def test_baseline_ratchet(tmp_path: Path) -> None:
    """Defect: baselined markdown debt can grow, or the baseline rejects the debt it records."""
    root = write_repo(tmp_path, {"doc.md": "# T\n\na \nb \n"})
    assert main(["baseline", "--root", str(root)]) == 0
    rows = json.loads((root / "standard-baseline.json").read_text(encoding="utf-8"))
    assert {"rule": "R11", "path": "doc.md", "key": "trailing-whitespace", "value": 2} in rows
    assert r11(root) == set()
    (root / "doc.md").write_text("# T\n\na \nb \nc \n", encoding="utf-8")
    assert r11(root) == {"doc.md trailing-whitespace"}


def test_fix_repairs_safe_problems_only(tmp_path: Path) -> None:
    """Defect: `standard fix` leaves fixable problems, changes code blocks, or is not idempotent."""
    text = "# T\nText  \nmore\t\n## A\n- a\n\n```py\nx = 1   \n```\nend   \n\n\n"
    root = write_repo(tmp_path, {"doc.md": text, "keep.md": "## first\n"})
    assert main(["fix", "--rule", "R11", "--root", str(root)]) == 0
    fixed = (root / "doc.md").read_text(encoding="utf-8")
    assert fixed == "# T\n\nText  \nmore\n\n## A\n\n- a\n\n```py\nx = 1   \n```\n\nend\n"
    assert r11(root) == {"keep.md heading-first"}
    main(["fix", "--rule", "R11", "--root", str(root)])
    assert (root / "doc.md").read_text(encoding="utf-8") == fixed


def test_external_links(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Defect: `--external` misses a dead URL, flags a live one, or re-asks the network for a cached live URL."""
    calls: list[str] = []

    def fake(url: str, timeout: float) -> int | None:
        calls.append(url)
        return {"https://live.example/": 200, "https://dead.example/": 404}.get(url)

    monkeypatch.setattr(ext, "probe", fake)
    doc = "# T\n\n[a](https://live.example/) <https://dead.example/> https://down.example/x.\n"
    root = write_repo(tmp_path, {"doc.md": doc})
    cache = tmp_path / "cache.json"
    report = run_check(root, online_check=Online(external=True, cache=cache))
    assert {(v.key, v.baselinable) for v in report.errors} == {("link-external", False)}
    assert "https://dead.example/" in report.errors[0].message
    assert any("https://down.example/x" in w for w in report.warnings)
    calls.clear()
    run_check(root, online_check=Online(external=True, cache=cache))
    assert "https://live.example/" not in calls and "https://dead.example/" in calls
    config = '[package]\nroots = ["src"]\n\n[markdown]\nexternal_ignore = ["https://dead.example/"]\n'
    (root / "standard.toml").write_text(config, encoding="utf-8")
    assert (
        run_check(root, online_check=Online(external=True, cache=cache)).errors == []
    )  # e.g. private repos: 404 without a login
