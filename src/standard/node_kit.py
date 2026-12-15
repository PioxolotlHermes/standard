"""The shipped node kit: one `npm ci` serves ESLint (ADR 0007) and html-validate + stylelint (ADR 0010).

The checker stays stdlib-only: node and npm come from PATH (CI installs the `nodejs-wheel` package), the linters and
ESLint's parsers from the pinned lock file in `configs/node-kit`. The kit is installed once per lock/config hash into
the user cache, so only the first run needs the network and the ESLint and HTML/CSS runs share the install.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from importlib import resources
from pathlib import Path

from standard.overrides import Limits

KIT = ("package.json", "package-lock.json", "eslint.standard.ci.mjs", "web-lint.mjs")
CHUNK = 400  # files per ESLint run: keeps the command line short on repos with thousands of files


class KitError(Exception):
    """The kit could not be installed or a linter crashed: the files are not measured."""


def node_tools() -> tuple[str, str] | None:
    node, npm = shutil.which("node"), shutil.which("npm")
    return (node, npm) if node and npm else None


def _kit_texts() -> dict[str, bytes]:
    folder = resources.files("standard") / "configs" / "node-kit"
    return {name: (folder / name).read_bytes() for name in KIT}


def _cache_root() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "pioxolotl-standard"


def kit_dir(npm: str) -> Path:
    """Installed kit for the shipped lock + config (`npm ci` into a temp dir, then an atomic rename)."""
    texts = _kit_texts()
    digest = hashlib.sha256(b"".join(texts[name] for name in KIT)).hexdigest()[:16]
    final = _cache_root() / f"node-kit-{digest}"
    if all((final / "node_modules" / name).is_dir() for name in json.loads(texts[KIT[0]])["devDependencies"]):
        return final
    final.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="node-kit-", dir=final.parent))
    for name, data in texts.items():
        (work / name).write_bytes(data)
    cmd = [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel=error"]
    done = subprocess.run(cmd, cwd=work, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        shutil.rmtree(work, ignore_errors=True)
        raise KitError(f"npm ci for the node kit failed: {done.stderr.strip()[-500:]}")
    try:
        work.rename(final)
    except OSError:  # a parallel run installed it first
        shutil.rmtree(work, ignore_errors=True)
    return final


def _run_chunk(node: str, kit: Path, root: Path, rels: list[str], limits: Limits) -> list[dict[str, object]]:
    env = {
        **os.environ,
        "STANDARD_FUNCTION_LINES": str(limits.function_lines),
        "STANDARD_COMPLEXITY": str(limits.complexity),
    }
    cmd = [node, str(kit / "node_modules/eslint/bin/eslint.js"), "--config", str(kit / KIT[2])]
    cmd += ["--format", "json", "--no-warn-ignored", "--", *rels]
    done = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, check=False)
    if done.returncode not in (0, 1):  # 1 = findings; 2 = config error or crash
        raise KitError(f"ESLint exited {done.returncode}: {done.stderr.strip()[-500:]}")
    data: list[dict[str, object]] = json.loads(done.stdout)
    return data


def run_eslint(root: Path, rels: list[str], limits: Limits) -> list[dict[str, object]]:
    """ESLint's JSON results for `rels` (repo-relative), or KitError when node/npm or the kit fail."""
    tools = node_tools()
    if tools is None:
        raise KitError("node and npm are not on PATH")
    kit = kit_dir(tools[1])
    out: list[dict[str, object]] = []
    for start in range(0, len(rels), CHUNK):
        out += _run_chunk(tools[0], kit, root, rels[start : start + CHUNK], limits)
    return out


def run_web_lint(kind: str, root: Path, rels: list[str], timeout: int) -> list[dict[str, object]]:
    """html-validate (`kind` html) or stylelint (css) findings {file, rule, line, message} with the shipped config."""
    tools = node_tools()
    if tools is None:
        raise KitError("node and npm are not on PATH")
    kit = kit_dir(tools[1])
    name = "htmlvalidate.standard.json" if kind == "html" else "stylelint.standard.json"
    with resources.as_file(resources.files("standard") / "configs" / name) as config:
        cmd = [tools[0], str(kit / KIT[3]), kind, str(config)]
        done = subprocess.run(
            cmd, cwd=root, input=json.dumps(rels), capture_output=True, text=True, check=False, timeout=timeout
        )
    if done.returncode != 0:
        raise KitError(f"{kind} lint exited {done.returncode}: {done.stderr.strip()[-500:]}")
    data = json.loads(done.stdout)
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []
