import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/check_probe_text.py"


def doc(gid="0x0100", ink=True):
    pixels = [[0] * 16 for _ in range(16)]
    pixels[0][0] = int(ink)
    return {"schema": 1, "source": "Synthetic test marks", "glyphs": [
        {"unicode": "中", "glyph_id": gid, "pixels": pixels}]}


class ProbeTextPreflightTests(unittest.TestCase):
    def call(self, glyphs, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "--glyphs", str(glyphs), *args],
                              capture_output=True, text=True)

    def test_two_pages_same_file_input_no_rom_or_toolchain(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            glyphs = p / "glyph.json"
            glyphs.write_text(json.dumps(doc(), ensure_ascii=False), encoding="utf8")
            text = "中A！\n中1。\f中B？\n中2！"
            source = p / "text.txt"
            source.write_bytes(text.encode("utf8"))
            args = self.call(glyphs, "--text", text)
            file = self.call(glyphs, "--text-file", str(source))
            self.assertEqual(args.returncode, 0, args.stderr)
            self.assertEqual(file.returncode, 0, file.stderr)
            x, y = json.loads(args.stdout), json.loads(file.stdout)
            for key in x:
                self.assertEqual(x[key], y[key])
            self.assertEqual(x["page_count"], 2)
            self.assertEqual(x["line_count"], 4)
            self.assertEqual(x["line_width_budgets"], [44, 44, 44, 44])
            self.assertFalse(x["blank_glyph_warning"])
            self.assertEqual(x["runtime"], "UNOBSERVED")
            self.assertEqual(sorted(f.name for f in p.iterdir()), ["glyph.json", "text.txt"])

    def test_blank_glyph_is_explicit_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            glyphs = Path(tmp) / "g.json"
            glyphs.write_text(json.dumps(doc(ink=False), ensure_ascii=False), encoding="utf8")
            result = self.call(glyphs, "--text", "中中")
            self.assertEqual(result.returncode, 0, result.stderr)
            details = json.loads(result.stdout)
            self.assertTrue(details["blank_glyph_warning"])
            self.assertEqual(details["blank_private_characters"], ["中"])

    def test_missing_glyph_ff_id_and_layout_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            glyphs = Path(tmp) / "g.json"
            glyphs.write_text(json.dumps(doc(), ensure_ascii=False), encoding="utf8")
            for text in ("中文", "中\n", "中" * 15, "中\f中\f中"):
                with self.subTest(text=text):
                    self.assertNotEqual(self.call(glyphs, "--text", text).returncode, 0)
            self.assertIn("文", self.call(glyphs, "--text", "中文").stderr)
            glyphs.write_text(json.dumps(doc("0x01FF"), ensure_ascii=False), encoding="utf8")
            self.assertIn("StringCopy", self.call(glyphs, "--text", "中").stderr)
