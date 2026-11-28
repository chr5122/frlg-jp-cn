"""Rebuild the final 2.6 updates from exact intermediate Chinese builds.

Not a build from Japanese originals. All labels, font maps and ROMs are caller-owned.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / "tools"))
from frlg.rom import GateError, Image, sha
from patch_rom import load_recipe

PROFILES = {
    "firered": ("47654904d8a362adbe21f82703189a515343b43fbe877535ba1bd453b56e21b9",
                "a846ebc73d426095c245de0e3a66628c882bb685b1d0f38376c019e18b05a5d3"),
    "leafgreen": ("7da09f937c2e57d28511aa2fad8c9d93edec253682e023fc59938fba427f60bd",
                  "09c4a24cad2ce9c361da5c27dc35c25d585e7918fa2f4a77815b892ffbe0caa1"),
}
LABEL_KEYS = {"eligible_before", "eligible_after", "ineligible_before", "ineligible_after",
              "not_selected", "confirm_first", "confirm_second"}


def load_map(path: Path):
    result = {}
    with path.open(encoding="utf8", newline="") as handle:
        for row in csv.DictReader(handle):
            if not row.get("glyph_id"):
                continue
            char = row["unicode"]
            if not char:
                continue
            if len(char) != 1:
                raise GateError("glyph map keys must be single characters")
            gid = int(row["glyph_id"], 0)
            if not 0 <= gid <= 0xAFF or (char in result and result[char] != gid):
                raise GateError("invalid or conflicting glyph map entry")
            result[char] = gid
    return result


def encode_labels(labels, mapping):
    if not isinstance(labels, dict) or set(labels) != LABEL_KEYS:
        raise GateError("labels must contain exactly the seven documented fields")
    expected_lengths = dict(eligible_before=4, eligible_after=4, ineligible_before=4,
                            ineligible_after=4, not_selected=3, confirm_first=1, confirm_second=1)
    result = {}
    for key, length in expected_lengths.items():
        value = labels[key]
        if not isinstance(value, str) or len(value) != length:
            raise GateError(f"invalid length for {key}")
        encoded = bytearray()
        for char in value:
            if char not in mapping:
                raise GateError(f"unallocated character in {key}: {char!r}")
            gid = mapping[char]
            if 0xff in (gid >> 8, gid & 255):
                raise GateError(f"FF byte in {key} glyph ID")
            encoded.extend((0xf7, gid >> 8, gid & 255))
        result[key] = bytes(encoded) + b"\xff"
    return result


def compile_gate(prefix):
    with tempfile.TemporaryDirectory() as tmp:
        obj, binary = Path(tmp) / "gate.o", Path(tmp) / "gate.bin"
        subprocess.run([prefix + "as", "-mcpu=arm7tdmi", "-mthumb", str(ROOT / "shared/patches/link_ghost_gate.s"), "-o", str(obj)], check=True, capture_output=True)
        subprocess.run([prefix + "objcopy", "-O", "binary", str(obj), str(binary)], check=True, capture_output=True)
        payload = binary.read_bytes()
    if len(payload) != 60 or sha(payload) != "223a4e9ef044ea49b8d984ecd99a219a70a471743bdfc2ffa6325102d7d9b571":
        raise GateError("compiled LeafGreen gate mismatch")
    return payload


def build(parent: bytes, game: str, labels: dict, gate: bytes | None = None):
    if game not in PROFILES or len(parent) != 0x1000000 or sha(parent) != PROFILES[game][0]:
        raise GateError("requires the exact documented 2.6 intermediate parent")
    out = bytearray(parent)
    def patch(at, old, new):
        if len(old) != len(new) or out[at:at+len(old)] != old:
            raise GateError(f"unexpected preimage at {at:#x}")
        out[at:at+len(new)] = new
    def word(at):
        return int.from_bytes(out[at:at+4], "little")
    def ptr(x):
        return (0x08000000 + x).to_bytes(4, "little")
    fr = game == "firered"
    pool = 0xEFC000 if fr else 0x850800
    if out[pool:pool+0x100] != b"\xff" * 0x100:
        raise GateError("reserved text window is not empty")
    pos, neg = ((0x6D3AA4, 0x6D3AB4) if fr else (0xE03110, 0xE03120))
    patch(pos, labels["eligible_before"], labels["eligible_after"])
    patch(neg, labels["ineligible_before"], labels["ineligible_after"])
    for key, offset in (("not_selected", 0), ("confirm_first", 10), ("confirm_second", 14)):
        raw = labels[key]
        patch(pool + offset, b"\xff" * len(raw), raw)
    slots = ([(0x419AE8, 0x6D31D0, pool), (0x121980, 0x3DDE02, pool+10), (0x121984, 0x3DDE05, pool+14)] if fr else
             [(0x419A70, 0xE030EC, pool), (0x121958, 0x3DDC72, pool+10), (0x12195C, 0x3DDC75, pool+14)])
    for at, before, after in slots:
        patch(at, ptr(before), ptr(after))
    for at, old, new in ([(0x121934, "0622", "0722"), (0x12194E, "1822", "1322")] if fr else
                         [(0x12190C, "0622", "0722"), (0x121926, "1822", "1322")]):
        patch(at, bytes.fromhex(old), bytes.fromhex(new))
    if fr:
        for at in (0xFEE0D8, 0xFEE408, 0xFF67D4):
            patch(at, (0x8002).to_bytes(4, "little"), (0x8000).to_bytes(4, "little"))
        patch(0xEE2168, bytes.fromhex("022211420cd1094a11420bd0"), bytes.fromhex("0a4a11420ed00222114209d1"))
        positions = (0xFFE08A, 0xFFE0AE)
        patch(0x539C4, ptr(0x6D4CD0), ptr(0x744F34))
        if word(0x6F444) != 0x08744F34:
            raise GateError("existing save warning pointer mismatch")
    else:
        if gate is None or len(gate) != 60 or sha(gate) != "223a4e9ef044ea49b8d984ecd99a219a70a471743bdfc2ffa6325102d7d9b571":
            raise GateError("LeafGreen gate required")
        patch(0xFFC510, bytes(out[0xFFC510:0xFFC54C]), gate)
        patch(0xFEE270, (0x8002).to_bytes(4, "little"), (0x8000).to_bytes(4, "little"))
        positions = (0xFFE52E, 0xFFE552)
    patch(positions[0], bytes.fromhex("8046"), bytes.fromhex("8446"))
    patch(positions[1], bytes.fromhex("4046"), bytes.fromhex("6046"))
    result = bytes(out)
    if sha(result) != PROFILES[game][1]:
        raise GateError("output identity mismatch: check external labels and glyph map")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", choices=tuple(PROFILES), required=True)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--charmap", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="new file only; omit for in-memory verification")
    parser.add_argument("--arm-prefix", default="arm-none-eabi-")
    args = parser.parse_args()
    try:
        if args.output is not None and (args.output.exists() or args.output.is_symlink() or
                args.output.resolve() in {p.resolve() for p in (args.parent, args.charmap, args.labels)}):
            raise GateError("output must be a new file, not an input")
        sources = (args.parent, args.charmap, args.labels)
        fingerprints = {p: sha(p.read_bytes()) for p in sources}
        image = Image.load(args.parent, PROFILES[args.game][0], 0x1000000)
        mapping = load_map(args.charmap)
        labels = encode_labels(load_recipe(args.labels), mapping)
        gate = compile_gate(args.arm_prefix) if args.game == "leafgreen" else None
        result = build(image.data, args.game, labels, gate)
        if any(sha(p.read_bytes()) != fingerprints[p] for p in sources):
            raise GateError("an input changed during build")
        if args.output is not None:
            with args.output.open("xb") as handle:
                handle.write(result)
            if sha(args.output.read_bytes()) != PROFILES[args.game][1]:
                raise GateError("output readback mismatch")
            if any(sha(p.read_bytes()) != fingerprints[p] for p in sources):
                raise GateError("an input changed during output write")
        print(json.dumps({"game": args.game, "output_sha256": sha(result), "written": args.output is not None,
                          "from_japanese_original": False, "runtime": "UNOBSERVED"}, indent=2))
        return 0
    except (GateError, OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
