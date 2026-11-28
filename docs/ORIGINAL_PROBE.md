# 从日版原版到游戏内显示：首句实验

这是把原版、调用者自备字形和自定义文字接起来的实验入口。它替换新游戏大木博士的第一段，支持最多两页、每页最多两行；后续对白仍是日文。

**不是当前2.3汉化的构建器，也不是通用中文引擎。** 实验会缩短原第一段并加一次按键等待，不能作为完整剧情译文发布。不要用于正式游玩存档，不提供ROM下载。

## 运行

需要Python≥3.10、GNU Arm binutils，以及自己合法持有的精确日版Rev0。输入SHA沿用[原版入口](EDIT_ORIGINAL.md)的两枚固定身份。

也可以先生成空白字形模板，无需手写16×16矩阵：

```sh
mkdir -p build
python3 -B tools/create_glyph_template.py --text '中文中' --source '自己绘制，允许用于本实验' --output build/my_glyphs.json
```

模板按首次出现的顺序为不同字符分配编号，重复字符共用同一字形。请在JSON的每个`pixels`矩阵中自行绘制；取值0是空白，1和2是笔画像素，仅左上12×12区域可有笔画。**生成的是全空白模板，直接构建不会显示文字**。`--source`由使用者填写字形来源及许可，工具不核实授权。模板文件必须是新文件；不要把私人素材提交到仓库。实验支持自绘字、原生英文字母、数字、空格和标点`！`、`？`、`。`，不接受其他原生字符或控制符。原生字符不会分配到自绘字库。

在构建 ROM 之前，可以先检查对白是否符合本实验的字形、分页和宽度限制：

```sh
python3 -B tools/check_probe_text.py --glyphs build/my_glyphs.json --text '中中中'
# 或者使用含对白的 UTF-8 文本文件：
python3 -B tools/check_probe_text.py --glyphs build/my_glyphs.json --text-file build/dialogue.txt
```

预检不需要 ROM、汇编工具或网络，也不会写出文件。报告列出每行保守宽度、分页和使用的私有字形；`blank_glyph_warning` 为 `true` 时说明正文中有尚未绘制笔画的字形。缺字、超宽、无效控制符和包含 `FF` 字节的字形编号会报错。空白字形只发出警告，是否有意留空由使用者判断。预检通过不表示游戏画面、硬件或完整汉化已验证。

也可以用普通文本编辑器画一个12行、每行12个字符的网格：`.`代表空白，`1`和`2`代表两种笔画像素。例如下面是独立绘制的测试标记，并不是正式中文字库：

```text
............
..11111111..
.....1......
.....1......
..11111111..
.....1......
.....1......
.....1......
..11111111..
.....1......
.....1......
............
```

将网格保存为`build/zhong.txt`，在模板里的“中”填入笔画，输出到新文件：

```sh
python3 -B tools/edit_glyph.py --glyphs build/my_glyphs.json --char '中' --grid build/zhong.txt --output build/my_drawn.json
python3 -B tools/edit_glyph.py --glyphs build/my_drawn.json --char '中'
```

第二条命令只读预览。每次编辑只修改指定字形，并要求新的输出文件；连续画多个字时，将上一次的输出作为下一次输入。网格必须严格为12×12，格式错误会拒绝。此预览只显示输入像素，不代表游戏内的字体或设备显示已验证。

填写模板后运行下列命令（若采用上面的网格示例，将命令中的`build/my_glyphs.json`改为`build/my_drawn.json`）；也可按[字库流程](FONT_PIPELINE.md)生成包含简单测试笔画的`build/my_glyphs.json`。`--text`必须与已绘制的字符对应：

```sh
# 默认只在内存中构建和检查。
python3 -B tools/build_original_probe.py --game leafgreen-jp-rev0 --original /path/to/BPGJ-original.gba --glyphs build/my_glyphs.json --text '中中中'

# 需要运行实验时，显式指定新文件；已有文件和输入原件均不可覆盖。
python3 -B tools/build_original_probe.py --game leafgreen-jp-rev0 --original /path/to/BPGJ-original.gba --glyphs build/my_glyphs.json --text '中中中' --output build/leafgreen-probe.gba

# 火红单独核对本版消费者；不靠固定地址差猜测。
python3 -B tools/build_original_probe.py --game firered-jp-rev0 --original /path/to/BPRJ-original.gba --glyphs build/my_glyphs.json --text '中中中' --output build/firered-probe.gba
```

不在PATH中的工具链可通过--arm-prefix指定，例如/path/to/arm-none-eabi-。输出前检查完整原版身份、原跳转、首段消费者与解码器哈希、原引用、新池FF、实际差异和保护区；写出后重读并核对两个输入未变。

需要两行时，在`--text`的引号内输入实际换行（不是输入反斜杠和字母n）；例如macOS或Linux的shell：

```sh
python3 -B tools/build_original_probe.py --game leafgreen-jp-rev0 --original /path/to/BPGJ-original.gba --glyphs build/my_drawn.json --text '中！中。
中？中！' --output build/leafgreen-two-line.gba
```

两行共用同一字库；需要为每个使用到的私有字符绘制字形。模板工具的`--text`也接受同样的实际换行。报告的`line_width_budgets`逐行列出保守宽度。

还可用实际换页字符分隔最多两页。以下是macOS或Linux shell示例；`printf`生成的换页符由工具转成游戏中的翻页指令：

```sh
python3 -B tools/build_original_probe.py --game leafgreen-jp-rev0 --original /path/to/BPGJ-original.gba --glyphs build/my_drawn.json --text "$(printf '中A！\n中1。\f中B？\n中2！')" --output build/leafgreen-two-pages.gba
```

两页共用字库，总计最多28个字符。第一页停留等待按键，第二页结束时再次等待；模板工具也接受相同的换页字符。不能输入`{PAGE}`等控制码文本来代替。

也可以把相同的对白保存在 UTF-8 文件里，让模板工具和构建器读取同一份内容：

```sh
printf '中A！\n中1。\f中B？\n中2！' > build/dialogue.txt
python3 -B tools/create_glyph_template.py --text-file build/dialogue.txt --source '自己绘制，允许用于本实验' --output build/from_text.json
# 绘制字形后，使用同一对白文件：
python3 -B tools/build_original_probe.py --game leafgreen-jp-rev0 --original /path/to/BPGJ-original.gba --glyphs build/my_drawn.json --text-file build/dialogue.txt --output build/leafgreen-file-probe.gba
```

`--text-file` 与 `--text` 二选一；文件逐字读取，包含文件结尾的换行、回车和换页符，**不会自动删掉末尾换行**。空行、Windows CRLF 中的回车或其他不支持的字符会被拒绝；请使用 UTF-8 和实际 LF 换行，不要输入转义形式的 `\\n` 或 `\\f`。构建报告包含文件内容的 SHA-256，但不上传文件。

打开新实验ROM，从头进入新游戏，翻过开场说明页，到大木博士首句。应看到自绘测试字；按A／B继续后回到日文对白。不要加载或创建存档，也不要把实验文件当作正式汉化发布版。

## 明确支持的范围

- 只替换首段，最多两页，每页一行或两行，每行1～14个字符，两页总共不超过28个字符，整段至少包含一个已分配私有字符；可混入原生英文字母、数字、空格以及`！`、`？`、`。`。自绘字按12px、原生字符保守按16px计算，每行最多168px。
- 页内两行之间只允许一个实际换行，两页之间只允许一个实际换页符；不接受空行、其他原生字符、动态姓名或其他控制符。构建器自行加入游戏控制码、FONT_MALE和WAIT／END，避免未经验证的场景扩张。
- 首段经原版StringCopy复制到显示RAM。包含FF字节的glyph ID（如0x01FF）在这一路径会被原生复制提前截断，因此本实验明确拒绝，**不会声称通用扫描已经兼容**。其它编码工具能产生该ID不等于所有原生消费者都支持。
- 不安装通用测宽、占位符展开、动态名称、菜单、帮助小字或战斗修复；本行的固定原生窗口不依赖新的通用测宽。原生非目标文字保持原分支。

## 接入与安全边界

本次直接从两版原版各自核对了首段代码、StringCopy调用和打印参数：

| 游戏 | 首段文本字面量槽 | 原文本指针 | 消费者范围（文件偏移） |
|---|---|---|---|
| 火红Rev0 | 0x130104 | 0x081AA211 | [0x1300CC,0x130124) |
| 叶绿Rev0 | 0x1300DC | 0x081AA1ED | [0x1300A4,0x1300FC) |

两版公共RenderText接入位置0x5814的8字节均核对前像。使用BX跳板，不借用低地址字体空隙：叶绿旧实验使用的0x1DB3A8在火红原版里并非全零，不能照搬。

新增实验独占窗口[0xB00000,0xB40000)只对精确原版有效，完整继承守卫、未用字模槽和FF尾；禁止把该窗口当作当前汉化版空闲区。布局为首16B守卫、代码0xB00010起、配置0xB00400、页表0xB00440、首句0xB00800、字库页0xB04000起。只改原跳转、该版首句字面量及这些新载荷，原生日文字库、字宽、存档代码、slot1和ROM头不变。

F7接入同时要求真实模板fontId=4、当前字节位于目标显示缓冲内，且整份RAM显示串与只读实验文本完全相同，才走新的四图块核心。模板+4是windowId，fontId在+5，不能混用。其它文字包括原生F7仍走原版分派；不能把本实验扩大到所有RAM字符串。

新汇编采用ARM7TDMI／Thumb1，没有固定返回地址猜读写。配置和原生回调仍由该版适配器提供，不是通用地址承诺。

## 验证和未完成项

合成测试覆盖错误原版、跳转／字面量／消费者／回调身份、非FF池、边界／重复／裁切、首句容量、FF内嵌ID拒绝、新文件写出和保护区。GNU Arm工具链不存在时汇编测试明确SKIP。

2026-10-29对两版原版分别从新游戏启动，在mGBA中用自绘测试字运行`中！中？中。`，截图确认三种标点与私有字交替显示，按键后继续原版对白；没有加载或导出存档。此结果只覆盖该示例，并不代表长度边界、其他菜单或目标设备已实测。

同日另测两行示例`中！中。`／`中？中！`：两版新游戏截图均显示两行，按键后继续原版对白。

2026-10-31，两版原版分别从新游戏运行两行、每行14个自绘测试字的168px边界样例，截图显示两行完整，按键后继续原版对白；另运行`中 HP10！`／`中ok？`，截图确认中英文、数字、空格和标点混排。未加载或导出存档；并未逐一截图验证全部英文字母、数字和所有宽度组合，也未验证目标设备。

同日两版分别运行`中A！`／`中1。`和`中B？`／`中2！`两页示例，截图确认按键翻页、第二页文字和继续原版对白。总长28字符、四行的分页边界只做了合成检查，未作游戏内验收。

构建器本身永远报告runtime=UNOBSERVED，不能凭构建日志冒称游戏显示通过。实际运行证据另记在[验证记录](VALIDATION.md)。本实验尚无Delta、GBARunner3或真机验收，也不是全游戏回归；完整原版中文引擎仍需通用字宽／扫描、多个字体档位、动态缓冲和完整资源编排。
