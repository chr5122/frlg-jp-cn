import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from frlg.rom import GateError

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/build_26_update.py"
spec = importlib.util.spec_from_file_location("build_26_update", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def example_labels():
    return dict(eligible_before="ABCD", eligible_after="ABCD", ineligible_before="EFGH",
                ineligible_after="EFGH", not_selected="ABC", confirm_first="A", confirm_second="B")


class Build26UpdateTests(unittest.TestCase):
    def test_label_validation_and_ff_termination(self):
        table = {chr(65+i): 0x100+i for i in range(8)}
        result = module.encode_labels(example_labels(), table)
        self.assertEqual(result["not_selected"], bytes.fromhex("f70100f70101f70102ff"))
        invalid = example_labels(); invalid["not_selected"] = "XXX"
        with self.assertRaisesRegex(GateError, "unallocated"):
            module.encode_labels(invalid, table)
        table["A"] = 0x1ff
        with self.assertRaisesRegex(GateError, "FF byte"):
            module.encode_labels(example_labels(), table)
        invalid = example_labels(); invalid["extra"] = "A"
        with self.assertRaisesRegex(GateError, "seven"):
            module.encode_labels(invalid, table)

    def test_firered_synthetic_parent_build_and_bad_preimage(self):
        mapping = {chr(65+i): 0x100+i for i in range(8)}
        labels = module.encode_labels(example_labels(), mapping)
        parent = bytearray(b"\xff" * 0x1000000)
        def put(at, data):
            parent[at:at+len(data)] = data
        def ptr(at):
            return (0x08000000 + at).to_bytes(4, "little")
        put(0x6d3aa4, labels["eligible_before"])
        put(0x6d3ab4, labels["ineligible_before"])
        for at, value in [(0x419ae8, 0x6d31d0), (0x121980, 0x3dde02),
                          (0x121984, 0x3dde05), (0x539c4, 0x6d4cd0), (0x6f444, 0x744f34)]:
            put(at, ptr(value))
        for at, value in [(0x121934, "0622"), (0x12194e, "1822"),
                          (0xee2168, "022211420cd1094a11420bd0"),
                          (0xffe08a, "8046"), (0xffe0ae, "4046")]:
            put(at, bytes.fromhex(value))
        for at in (0xfee0d8, 0xfee408, 0xff67d4):
            put(at, (0x8002).to_bytes(4, "little"))
        baseline = bytes(parent)
        expected = bytearray(baseline)
        def change(at, value):
            expected[at:at+len(value)] = value
        for key, offset in [("not_selected", 0), ("confirm_first", 10), ("confirm_second", 14)]:
            change(0xefc000 + offset, labels[key])
        for at, value in [(0x419ae8, 0xefc000), (0x121980, 0xefc00a),
                          (0x121984, 0xefc00e), (0x539c4, 0x744f34)]:
            change(at, ptr(value))
        for at, value in [(0x121934, "0722"), (0x12194e, "1322"),
                          (0xee2168, "0a4a11420ed00222114209d1"),
                          (0xffe08a, "8446"), (0xffe0ae, "6046")]:
            change(at, bytes.fromhex(value))
        for at in (0xfee0d8, 0xfee408, 0xff67d4):
            change(at, (0x8000).to_bytes(4, "little"))
        with patch.dict(module.PROFILES, {"firered": (module.sha(baseline), module.sha(expected))}):
            self.assertEqual(module.build(baseline, "firered", labels), bytes(expected))
            bad = dict(labels); bad["confirm_first"] = b"\xf7\x01\x04\xff"
            with self.assertRaisesRegex(GateError, "output identity mismatch"):
                module.build(baseline, "firered", bad)

    def test_charmap_conflict_and_bad_parent_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            mapping = Path(tmp) / "m.csv"
            mapping.write_text("unicode,glyph_id\nA,0x100\nA,0x101\n", encoding="utf8")
            with self.assertRaisesRegex(GateError, "conflicting"):
                module.load_map(mapping)
            with self.assertRaisesRegex(GateError, "exact documented"):
                module.build(b"not a rom", "firered", {})

    def test_cli_refuses_output_overwriting_an_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input"
            path.write_bytes(b"unchanged")
            cmd = [sys.executable, "-B", str(SCRIPT), "--game", "firered", "--parent", str(path),
                   "--charmap", str(path), "--labels", str(path), "--output", str(path)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(path.read_bytes(), b"unchanged")
            self.assertIn("new file", result.stderr)

    def test_compiled_gate_identity(self):
        if not all(shutil.which("arm-none-eabi-" + name) for name in ("as", "objcopy")):
            self.skipTest("optional GNU Arm binutils not installed")
        self.assertEqual(len(module.compile_gate("arm-none-eabi-")), 60)

    def test_missing_toolchain_is_reported_as_failure(self):
        with patch.object(module.subprocess, "run", side_effect=FileNotFoundError("assembler missing")):
            with self.assertRaises(FileNotFoundError):
                module.compile_gate("missing-")
