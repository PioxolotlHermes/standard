"""R7 path for a STANDARD_REF bump: debt of rules the old pin did not measure may enter the baseline (ADR 0011)."""

import re
from collections.abc import Callable
from pathlib import PurePosixPath

from standard.files import JS_EXT, SIZE_ONLY_EXT
from standard.model import Key

WOODPECKER = (".woodpecker.yaml", ".woodpecker.yml", ".woodpecker/")  # where repos pin STANDARD_REF
PIN = re.compile(r"^([-+])\s*STANDARD_REF:\s*[\"']?([0-9a-f]{40})\b")
KOTLIN_EXT = frozenset({".kt", ".kts"})


def _suffix(path: str) -> str:
    return PurePosixPath(path).suffix


# Baseline entry classes in the order the standard started to measure them; index = era (ADR 0011).
ERAS: tuple[tuple[str, Callable[[str, str, str], bool]], ...] = (
    (
        "ADR 0006: UNMEASURED fuse, R2 for .kt .kts .sh .bash .html .css",
        lambda r, p, k: (
            (r == "UNMEASURED" and k in {"kotlin", "shell", "js"})
            or (r == "R2" and k == "" and _suffix(p) in SIZE_ONLY_EXT)
        ),
    ),
    (
        "ADR 0007: R3/R4 of JS/TS/Svelte from the ESLint kit",
        lambda r, p, k: r in {"R3", "R4"} and _suffix(p) in JS_EXT | {".svelte"},
    ),
    (
        "ADR 0008: Kotlin R3/R4 and ktlint R8 from detekt",
        lambda r, p, k: (r in {"R3", "R4"} and _suffix(p) in KOTLIN_EXT) or (r == "R8" and k.startswith("ktlint:")),
    ),
    (
        "ADR 0009: shellcheck R8, R2 for extensionless shebang scripts",
        lambda r, p, k: (
            (r == "R8" and k.startswith("shellcheck:"))
            or (r == "UNMEASURED" and k == "shell:R8")
            or (r == "R2" and k == "" and _suffix(p) == "")
        ),
    ),
    (
        "ADR 0010: html-validate and stylelint R8",
        lambda r, p, k: (
            (r == "R8" and k.startswith(("html-validate:", "stylelint:")))
            or (r == "UNMEASURED" and k in {"html:R8", "css:R8"})
        ),
    ),
)

# Published pins -> how many ERAS they already measure. An unknown old pin allows nothing (fail closed);
# a release that adds an era appends it to ERAS and its pins here, with an ADR.
PINS = {
    "265da57c8bcb28457126c2566766f279d08588d2": 0,
    "460ec416b91e9d5582ce07b13e41c721df7687bf": 0,
    "ef183d46933ec2bf74c674e08f3e68d68b58dd51": 1,
    "340d76bafe6a1778125a11c0e26d7aec9f9a40a1": 1,
    "bef19f5892ea1e438a4a4953e8db432305f38de6": 2,
    "6bd1c3fb16f1f093df934488d7bf14a970d29214": 2,
    "aeb655edfc59372753c815cff92333be794facc8": 2,
    "e2528b00b9390760d16e20a157de66896b97907e": 3,
    "4c2ea237126b9ecacd70b91e45fdea47f68fc384": 4,
    "b12b023ab2c31e2058ad65d5f5afe80e29b08f14": 5,
    "9251df79a59b8caf90910c7cc3790161951c6e3d": 5,
    "7029827e84c47c6b6f75b08cd687a0f85f112358": 5,
    "078502c0924770106dd28ff720be6ec3b67daec4": 5,
    "26d8cf09373e257e43d895f70f78afd008c4ec31": 5,
}


def old_pin(diff: str) -> str | None:
    """The STANDARD_REF the diff replaces: exactly one removed sha and an added sha that differs, else None."""
    pins: dict[str, set[str]] = {"-": set(), "+": set()}
    for line in diff.splitlines():
        if match := PIN.match(line):
            pins[match.group(1)].add(match.group(2))
    removed, added = pins["-"], pins["+"]
    return next(iter(removed)) if len(removed) == 1 and added and not removed & added else None


def frozen_by_bump(key: Key, pin: str | None) -> bool:
    """Baseline growth of `key` is the adoption debt of a rule the old `pin` did not measure yet."""
    era = PINS.get(pin or "")
    if era is None:
        return False
    rule, path, entry = key
    return any(matches(rule, path, entry) for _, matches in ERAS[era:])
