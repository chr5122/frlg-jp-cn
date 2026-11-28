# 从既有汉化版本复现双版本 2.6 的最后一段

此入口把两版最终一次功能更新整理成一个可执行构建步骤。**它需要此前的汉化父版，不能从日版原版直接构建完整 2.6**；父版、字表和文字不随仓库提供。需要从合法持有、经核实可使用的本地材料准备：

| 游戏 | 必需父版 | 父版 SHA-256 | 结果 |
| --- | --- | --- | --- |
| 火红 | BUILD0127，2.6 前一版 | `47654904d8a362adbe21f82703189a515343b43fbe877535ba1bd453b56e21b9` | BUILD0130，2.6 |
| 叶绿 | R102，2.6 前一版 | `7da09f937c2e57d28511aa2fad8c9d93edec253682e023fc59938fba427f60bd` | R103，2.6 |

不提供游戏 ROM、字库、完整译文或存档。必须使用父版对应的本地字表与本地译文；不要将它们提交到本仓库，除非已核实有权公开。脚本只处理显示，最终文件 SHA 必须与正式版本一致；不能用于修改其他版本。

## 1. 准备输入

字表为 UTF-8 CSV，至少包含 `unicode,glyph_id` 两列；每个字符的编号必须与父版实际字库一致。标签为 UTF-8 JSON，必须只有以下七个字段：

| 字段 | 用途 | 字数 |
| --- | --- | --- |
| `eligible_before` | 父版原出场资格文字 | 4 |
| `eligible_after` | 更新后的出场资格文字 | 4 |
| `ineligible_before` | 父版原不符合资格文字 | 4 |
| `ineligible_after` | 更新后的不符合资格文字 | 4 |
| `not_selected` | 尚未选择的提示 | 3 |
| `confirm_first`、`confirm_second` | 确定按钮的两个字 | 各 1 |

请从已有、可合法使用的工程资源准备文本；字符需在提供的字表中。输入中的缺字、错误父版、错误前像、输出身份不匹配和占用已有输出路径均会报错。

需要 Python 3.10 或以上。叶绿还需要 `arm-none-eabi-as` 和 `arm-none-eabi-objcopy`；可用 `--arm-prefix` 指定工具链路径前缀。火红不需要汇编工具。

## 2. 构建和校验

```sh
# 默认仅在内存中重建、核验 SHA，不写 ROM。
python3 -B tools/build_26_update.py --game firered --parent /path/to/BUILD0127.gba --charmap /path/to/map.csv --labels /path/to/labels.json
python3 -B tools/build_26_update.py --game leafgreen --parent /path/to/R102.gba --charmap /path/to/map.csv --labels /path/to/labels.json

# 需要输出时，指定尚不存在的新文件。
python3 -B tools/build_26_update.py --game firered --parent /path/to/BUILD0127.gba --charmap /path/to/map.csv --labels /path/to/labels.json --output /path/to/new-firered.gba
python3 -B tools/build_26_update.py --game leafgreen --parent /path/to/R102.gba --charmap /path/to/map.csv --labels /path/to/labels.json --output /path/to/new-leafgreen.gba
```

预期 SHA-256：火红 `a846ebc73d426095c245de0e3a66628c882bb685b1d0f38376c019e18b05a5d3`；叶绿 `09c4a24cad2ce9c361da5c27dc35c25d585e7918fa2f4a77815b892ffbe0caa1`。输出写出后重新读取并校验，所有输入均核对前后哈希。构建报告中的 `runtime=UNOBSERVED` 是构建器自身的范围：它不运行模拟器或验证目标设备。

## 3. 从日版原版到完整 2.6 还缺什么

1. **早期中文显示引擎与安装顺序**：公开仓库已有部分显示源码，尚未覆盖完整字体分流、所有安装点及双版本资源预留。
2. **正式字库、字表和完整译文**：这些资源未核清完整公开授权；需要获得许可，或提供可复现、来源清晰的外部输入。
3. **原版到上述父版的完整可执行构建链**：私有工程中存在分散脚本、不同历史父版和工具依赖，尚未整理为公开入口；仅有最终父版无法证明可以由日版原版独立构建。
4. **完整验证环境**：双版本自然流程、真实联机、GBARunner3 和设备测试均需要单独完成；历史截图不能替代新构建的运行验收。

本仓库的 [日版首段实验](ORIGINAL_PROBE.md) 只验证有限的文字显示，不能补齐以上缺口。上一版与正式版的身份、具体内容及本批验证边界见当前项目维护记录；不要以旧增量的成功声称完整原版构建已完成。
