"""Preflight the scoped original-text probe without a ROM or compiler."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frlg.original_probe import prepare_text
from frlg.rom import GateError, sha
from patch_rom import load_recipe


def run(glyphs: Path, line: str):
    before = sha(glyphs.read_bytes())
    *_, details = prepare_text(load_recipe(glyphs), line)
    if sha(glyphs.read_bytes()) != before:
        raise GateError("glyph input changed during validation")
    details["glyph_input_sha256"] = before
    details["blank_glyph_warning"] = bool(details["blank_private_characters"])
    return details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--glyphs", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text")
    group.add_argument("--text-file", type=Path)
    args = parser.parse_args()
    try:
        raw = args.text_file.read_bytes() if args.text_file is not None else None
        text = raw.decode("utf8") if raw is not None else args.text
        result = run(args.glyphs, text)
        if raw is not None:
            if args.text_file.read_bytes() != raw:
                raise GateError("text input changed during validation")
            result["text_input_sha256"] = sha(raw)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (GateError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
