"""Create a blank, caller-owned glyph input for the first-line experiment."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
from frlg.font_pack import build_font
from frlg.original_probe import NATIVE_TEXT, text_pages
from frlg.rom import GateError


def template(line: str, source: str) -> dict:
    pages = text_pages(line)
    lines = [item for page in pages for item in page]
    if not isinstance(source, str) or not source.strip():
        raise GateError("describe the source and permission for your own glyph input")
    # At most 28 characters; IDs 0x0100..0x011B contain no FF byte.
    characters = list(dict.fromkeys(c for c in "".join(lines) if c not in NATIVE_TEXT))
    if not characters:
        raise GateError("the experiment requires at least one private character")
    document = {"schema": 1, "source": source, "glyphs": [
        {"unicode": char, "glyph_id": f"0x{0x100 + index:04X}",
         "pixels": [[0] * 16 for _ in range(16)]}
        for index, char in enumerate(characters)
    ]}
    # Reuse the actual packer's character validation, including native glyphs.
    build_font(document)
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    text_input = parser.add_mutually_exclusive_group(required=True)
    text_input.add_argument("--text", help="up to two pages separated by form feed")
    text_input.add_argument("--text-file", type=Path, help="UTF-8 file containing exact text, including newline and form-feed characters")
    parser.add_argument("--source", required=True, help="describe the intended glyph source and permission")
    parser.add_argument("--output", type=Path, required=True, help="new JSON file only")
    args = parser.parse_args()
    try:
        if args.text_file is not None:
            if args.output.resolve() == args.text_file.resolve():
                raise GateError("output must not be the text input")
            line = args.text_file.read_bytes().decode("utf8")
        else:
            line = args.text
        document = template(line, args.source)
        encoded = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf8")
        with args.output.open("xb") as handle:
            handle.write(encoded)
        if args.output.read_bytes() != encoded:
            raise GateError("template readback mismatch")
        print("Blank template created. Draw your own pixels before building the experiment.")
        return 0
    except (GateError, OSError, ValueError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
