#!/usr/bin/env python3
"""Zero-dependency bundler for Home Assistant Lovelace card.

Concatenates modular source files under `frontend/` into a single self-contained
`ha/www/alice-shopping-card.js` file wrapped in an IIFE so HA + iOS Nabu Casa
only cache and load one atomic resource.

Usage:
    python scripts/build_card.py          # build ha/www/alice-shopping-card.js
    python scripts/build_card.py --check  # verify output matches sources (CI/tests)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "ha" / "www" / "alice-shopping-card.js"

MODULES = [
    "frontend/utils.js",
    "frontend/styles.js",
    "frontend/views/list_view.js",
    "frontend/views/deals_view.js",
    "frontend/views/menu_view.js",
    "frontend/views/history_view.js",
    "frontend/views/modals.js",
    "frontend/card.js",
]


def build_bundle() -> str:
    parts: list[str] = [
        "/* Alice Shopping Card — нативный дашборд списка покупок «Купить пожрать» для Home Assistant.",
        " * АВТОСБОРКА: редактируйте исходники в frontend/ и запускайте `python scripts/build_card.py`.",
        " */",
        "(() => {",
        '  "use strict";',
        "",
    ]
    for rel in MODULES:
        src_path = ROOT / rel
        if not src_path.exists():
            raise FileNotFoundError(f"Missing frontend module: {src_path}")
        code = src_path.read_text(encoding="utf-8").strip()
        parts.append(f"// ==================== {rel} ====================")
        parts.append(code)
        parts.append("")
    parts.append("})();")
    parts.append("")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build ha/www/alice-shopping-card.js from frontend/ modules.")
    parser.add_argument("--check", action="store_true", help="Exit with non-zero status if bundle is out of date.")
    args = parser.parse_args(argv)

    bundle = build_bundle()
    if args.check:
        if not OUTPUT.exists():
            print(f"MISSING: {OUTPUT}", file=sys.stderr)
            return 1
        current = OUTPUT.read_text(encoding="utf-8")
        if current != bundle:
            print(f"OUT OF SYNC: {OUTPUT} — run `python scripts/build_card.py`", file=sys.stderr)
            return 1
        print(f"OK: {OUTPUT.relative_to(ROOT)} is up to date ({len(bundle)} bytes)")
        return 0

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(bundle, encoding="utf-8", newline="\n")
    print(f"Built {OUTPUT.relative_to(ROOT)} from {len(MODULES)} modules ({len(bundle)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
