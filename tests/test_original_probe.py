import copy
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from frlg import original_probe as probe
from frlg.patching import PROFILES
from frlg.rom import GateError, sha, uint

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_original_probe", ROOT / "tools/build_original_probe.py")
CLI = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLI)
TEMPLATE_SPEC = importlib.util.spec_from_file_location("create_glyph_template", ROOT / "tools/create_glyph_template.py")
TEMPLATE = importlib.util.module_from_spec(TEMPLATE_SPEC)
TEMPLATE_SPEC.loader.exec_module(TEMPLATE)


def glyphs(gid=0x100):
    p = [[0]*16 for _ in range(16)]
    p[0][0] = p[11][11] = 1
    return dict(schema=1, source="Project-owned synthetic probe, MIT",
                glyphs=[dict(unicode="中", glyph_id=gid, pixels=p)])


class OriginalProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = "leafgreen-jp-rev0"
        cls.adapter = copy.deepcopy(probe.ADAPTERS[cls.game])
        parent = bytearray(b"\xff" * 0x1000000)
        parent[probe.HOOK:probe.HOOK+8] = probe.HOOK_BEFORE
        at = cls.adapter["slot"]
        parent[at:at+4] = cls.adapter["original_text"].to_bytes(4,"little")
        cls.parent = bytes(parent)
        cls.adapter["consumer_sha256"] = sha(cls.parent[cls.adapter["consumer_start"]:cls.adapter["consumer_end"]])
        cls.adapter["tile_sha256"] = sha(cls.parent[0x2F5C:0x2FE4])

    def setUp(self):
        contexts = [patch.dict(PROFILES, {self.game: dict(size=len(self.parent), sha256=sha(self.parent))}),
                    patch.dict(probe.ADAPTERS, {self.game: self.adapter}),
                    patch.object(probe, "compile_code", return_value=(b"\x70\x47", {}))]
        for context in contexts:
            result = context.start()
            self.addCleanup(context.stop)
        self.compiler = result

    def test_exact_writes_protected_data_and_full_reservation(self):
        result, report = probe.build(self.parent, self.game, glyphs(), "中中")
        self.assertEqual(result[probe.TEXT:probe.TEXT+11], bytes.fromhex("fc0604f70100f70100faff"))
        self.assertEqual(uint(result,self.adapter["slot"]), 0x08000000+probe.TEXT)
        self.assertEqual(uint(result,probe.HOOK+4), 0x08000000+probe.CODE+1)
        for lo,hi in ((0,0xC0),(0x6E000,0x92000),(0x1CEDD0,0x1F1118),(0x1F1344,0x1F1348)):
            self.assertEqual(result[lo:hi], self.parent[lo:hi])
        self.assertEqual(result[probe.POOL:probe.CODE], b"\xff"*16)
        self.assertEqual(result[probe.POOL_END-0x100:probe.POOL_END], b"\xff"*0x100)
        self.assertEqual(report["new_reservation"]["end"], probe.POOL_END)
        self.assertEqual(report["runtime"], "UNOBSERVED")
        self.assertFalse(report["complete_translation"])
        self.assertFalse(report["native_width_and_placeholder_hooks_installed"])

    def test_drawn_template_connects_to_original_probe(self):
        doc = TEMPLATE.template("中文中", "Self-drawn test pixels")
        doc["glyphs"][0]["pixels"][0][0] = 1
        doc["glyphs"][1]["pixels"][1][1] = 2
        result, report = probe.build(self.parent, self.game, doc, "中文中")
        self.assertEqual(result[probe.TEXT:probe.TEXT+14], bytes.fromhex("fc0604f70100f70101f70100faff"))
        self.assertEqual(report["glyph_count"], 3)

    def test_wrong_original_rejected_before_compiler(self):
        for parent, game in ((b"wrong",self.game),(self.parent,"unknown")):
            with self.subTest(game=game), self.assertRaises(GateError):
                probe.build(parent,game,glyphs(),"中")
        self.compiler.assert_not_called()

    def test_hook_slot_consumer_callback_pool_gates(self):
        cases = [(probe.HOOK,"dispatch"),(self.adapter["slot"],"literal"),
                 (self.adapter["consumer_start"],"consumer"),(0x2F5C,"tile decoder"),
                 (probe.POOL_END-1,"pool")]
        for at,message in cases:
            parent=bytearray(self.parent);parent[at]^=1;parent=bytes(parent)
            with patch.dict(PROFILES,{self.game:dict(size=len(parent),sha256=sha(parent))}):
                with self.subTest(at=at), self.assertRaisesRegex(GateError,message):
                    probe.build(parent,self.game,glyphs(),"中")
        self.compiler.assert_not_called()

    def test_text_limits_and_native_copy_ff_rejection(self):
        for line in ("", "中"*15, "文", "。", "中-", "{PLAYER}", "中\n", "中" * 11 + "。" * 3):
            with self.subTest(line=line), self.assertRaises(GateError):
                probe.build(self.parent,self.game,glyphs(),line)
        for gid in (0xFF,0x1FF,0xAFF):
            with self.subTest(gid=gid), self.assertRaisesRegex(GateError,"StringCopy"):
                probe.build(self.parent,self.game,glyphs(gid),"中")
        self.compiler.assert_not_called()

    def test_native_punctuation_interleaved_and_width_bound(self):
        result, report = probe.build(self.parent, self.game, glyphs(), "中！中？中。")
        self.assertEqual(result[probe.TEXT:probe.TEXT+17], bytes.fromhex("fc0604f70100abf70100acf70100adfaff"))
        self.assertEqual(report["maximum_ink_width"], 84)
        self.assertEqual((report["glyph_count"], report["character_count"]), (3, 6))
        _, report = probe.build(self.parent, self.game, glyphs(), "中" * 10 + "。" * 3)
        self.assertEqual(report["maximum_ink_width"], 168)

    def test_two_lines_and_independent_width_limits(self):
        result, report = probe.build(self.parent, self.game, glyphs(), "中！\n中？")
        self.assertEqual(result[probe.TEXT:probe.TEXT+14], bytes.fromhex("fc0604f70100abfef70100acfaff"))
        self.assertEqual((report["line_count"], report["line_width_budgets"]), (2, [28, 28]))
        _, report = probe.build(self.parent, self.game, glyphs(), "中" * 14 + "\n" + "中" * 14)
        self.assertEqual(report["line_width_budgets"], [168, 168])
        for line in ("\n中", "中\n", "中\n中\n中", "中\n" + "中" * 15, "中\n" + "中" * 11 + "。" * 3):
            with self.subTest(line=line), self.assertRaises(GateError):
                probe.build(self.parent, self.game, glyphs(), line)

    def test_pagination_bounded_and_encoded(self):
        result, report = probe.build(self.parent, self.game, glyphs(), "中！\f中？")
        self.assertEqual(result[probe.TEXT:probe.TEXT+14], bytes.fromhex("fc0604f70100abfbf70100acfaff"))
        self.assertEqual((report["page_count"], report["line_count"]), (2, 2))
        _, report = probe.build(self.parent, self.game, glyphs(), "中"*7+"\n"+"中"*7+"\f"+"中"*7+"\n"+"中"*7)
        self.assertEqual((report["text_size"], report["page_count"]), (92, 2))
        for line in ("\f中", "中\f", "中\f中\f中", "中"*14+"\n"+"中"*14+"\f中"):
            with self.subTest(line=line), self.assertRaises(GateError):
                probe.build(self.parent, self.game, glyphs(), line)

    def test_native_latin_digits_space_are_not_private_glyphs(self):
        result, report = probe.build(self.parent, self.game, glyphs(), "中 HP10！\n中ok？")
        expected = bytes.fromhex("fc0604f7010000c2caa2a1abfef70100e3dfacfaff")
        self.assertEqual(result[probe.TEXT:probe.TEXT+len(expected)], expected)
        self.assertEqual(report["line_width_budgets"], [108, 60])
        self.assertEqual((report["glyph_count"], report["line_count"]), (2, 2))
        with self.assertRaises(GateError):
            probe.build(self.parent, self.game, glyphs(), "HP10")

    def test_layout_pages_and_missing_pages(self):
        result,report=probe.build(self.parent,self.game,glyphs(0xA00),"中"*14)
        self.assertEqual(report["maximum_ink_width"],168)
        self.assertEqual(uint(result,probe.CONFIG+4),11)
        blank=uint(result,probe.CONFIG+8)
        self.assertEqual(uint(result,probe.TABLE),blank)
        self.assertEqual(uint(result,probe.TABLE+10*4),0x08000000+probe.FONT)
        self.assertEqual(result[probe.TEXT+45:probe.TEXT+47],bytes.fromhex("faff"))

    def test_cli_dry_run_new_only_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent,source,out=(Path(tmp)/name for name in ("original.gba","glyphs.json","new.gba"))
            parent.write_bytes(self.parent);source.write_text(json.dumps(glyphs()),encoding="utf8")
            self.assertFalse(CLI.run(parent,self.game,source,"中")["written"])
            self.assertFalse(out.exists())
            report=CLI.run(parent,self.game,source,"中",out)
            self.assertTrue(report["written"])
            self.assertEqual(sha(out.read_bytes()),report["output_sha256"])
            self.assertEqual(parent.read_bytes(),self.parent)
            for target in (parent,source,out):
                with self.subTest(target=target), self.assertRaises(GateError):
                    CLI.run(parent,self.game,source,"中",target)

    def test_cli_text_file_passes_exact_pages_and_guards_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dialogue.txt"
            raw = "中A！\n中1。\f中B？".encode("utf8")
            path.write_bytes(raw)
            args = ["probe", "--original", "original.gba", "--game", self.game,
                    "--glyphs", "glyphs.json", "--text-file", str(path)]
            with patch.object(sys, "argv", args), patch.object(CLI, "run", return_value={}) as runner:
                self.assertEqual(CLI.main(), 0)
                self.assertEqual(runner.call_args.args[3], raw.decode("utf8"))
            with patch.object(sys, "argv", args + ["--output", str(path)]), patch.object(CLI, "run") as runner:
                self.assertEqual(CLI.main(), 1)
                runner.assert_not_called()
            self.assertEqual(path.read_bytes(), raw)
            path.write_bytes(b"\xff")
            with patch.object(sys, "argv", args), patch.object(CLI, "run") as runner:
                self.assertEqual(CLI.main(), 1)
                runner.assert_not_called()

    def test_production_cli_wrong_input_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent,source,out=(Path(tmp)/name for name in ("original.gba","glyphs.json","new.gba"))
            parent.write_bytes(b"wrong");source.write_text(json.dumps(glyphs()),encoding="utf8")
            result=subprocess.run([sys.executable,"-B",str(ROOT/"tools/build_original_probe.py"),
                                   "--original",str(parent),"--game",self.game,"--glyphs",str(source),
                                   "--text","中","--output",str(out)],cwd=tmp,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn("identity mismatch",result.stderr)
            self.assertFalse(out.exists())


class OriginalProbeAssemblyTests(unittest.TestCase):
    def test_real_compiler_and_adapter_bindings(self):
        if not all(shutil.which("arm-none-eabi-"+name) for name in ("as","ld","objcopy")):
            self.skipTest("optional GNU Arm binutils not installed")
        code,sources=probe.compile_code(13)
        self.assertEqual(len(code),244)
        # Actual template +4 is windowId; +5 is fontId. Old probe guard missed F7.
        self.assertEqual(code[4:6],bytes.fromhex("7079"))
        self.assertIn("shared/patches/cn_original_probe.s",sources)
        self.assertNotEqual(probe.ADAPTERS["firered-jp-rev0"]["consumer_sha256"],
                            probe.ADAPTERS["leafgreen-jp-rev0"]["consumer_sha256"])
