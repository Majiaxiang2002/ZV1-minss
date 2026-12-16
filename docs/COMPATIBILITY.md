# 兼容性与静态审计（ZV-1 2.01）

## 结论摘要

Min SS 补丁**只修改 `/usr/lib/viewUnified2.so` 一个文件中的 8 处、13 个差异字节**：

- 6 处位于 `.rel.dyn` 的 6 个 `r_info` 符号索引字段（仅改符号索引字节）
- 1 处为曝光页构造调用中的条目计数立即数 `5 → 6`
- 1 处为曝光页 children 字面量低 16 位，指向备用槽位数组 `0xb8a89c`

不修改 `.text` 中的 LUT hook 站点，不修改 `.got`、`.dynsym`、`.dynstr`、`.dynamic`、`DT_NEEDED`，不修改 `CautionConfig.so`、Backup 属性或 WBI 分区。

## 与 ZV1-Custom LUT 的兼容性

本机已验证安装的 LUT 文件哈希（与 `build_out/zv1-lut-upstream/prebuilt` 一致）：

| 文件 | SHA-256 |
|---|---|
| `libzvc_preload.so` | `eab4180c6d03fd3f4be6b8e6eb4c3ad7b26f16204325fd12b68263b9548fefd2` |
| `style_menu.bin` | `fb7a347ef93ada5833ec5f1bf78cad7d1137be8fd2fba845a41c08b32855f471` |
| `lut_view.bin` | `deafbe7e34eab2b823ac1fd06d06c987377ffa59ee1cc4b1336c61d72aae0dd0` |

LUT 运行期对 `viewUnified2.so` 代码/数据注入的站点（来自已安装包 manifest 与 `zvc_boot.c`）：

- `style_menu`: `+0x7f4d30` (16B), `+0x7f572c` (8B), cave `+0xa6ea30..+0xa71910` (zero run)
- `lut_view`: `+0x867140`, `+0x865b88`, `+0x864844`, `+0x7f50cc`, `+0x2d2c24`, `+0x2dbbd4`
- `custom_icons/belt`: `+0x843dbc`, `+0x8447ac`
- 其他已列 gates：`+0x9f0cf0`, `+0x9f0d70`, `+0x7f40b2`, `+0x8636b0`, `+0x7f57f8`

与 Min SS 改动位置（`0x16b2b4..0x16c3e8` 重定位区、`0x2f2a2c`、`0x2f2fdc..0x2f2fdf`）**逐一比较无重叠**。

LUT 运行期 guard 校验的是上述 hook 站点原字节；本补丁不改变这些站点，因此 LUT 的站点校验仍会通过。LUT 的 preload 仅启动 `zvc_boot.elf`，不校验 `viewUnified2.so` 整文件哈希。LUT 菜单是在 `ViewSettingMenu` 根节点上增加第 7 个 tab / 注入自定义控件；Min SS 改的是曝光页（第 7/12 页）内部的 children 数组与计数，不改根 tab 结构。触摸逻辑 `zvp_menu_touch_visible_rows()` 明确支持最多 6 行，曝光页从 5 行变 6 行仍在范围内。

## 与 5GHz Wi-Fi 的兼容性

5GHz 改动只在 `CautionConfig.so`：

- 原厂 SHA-256：`5b0152c3c936a26b2638023916bc739e2ec54804240296fe8f16af36d22cd11a`
- 5GHz 后 SHA-256：`34ff075845b6b897ed6b0af7e310d209ea7d4eb8ac9afbcedcddabd45823367f`
- 差异：**仅 1 字节** `0xcafb00: 0x15 → 0x0b`
- `.dynsym` / `.dynstr` 完全一致

Min SS 的 6 个槽位引用通过符号名由动态链接器解析到 `CautionConfig.so` 的导出符号；补丁前后 6 个符号在 5GHz 版 `CautionConfig.so` 中仍全部存在且地址不变。已用 `verify_candidate.py --caution` 分别对原厂和 5GHz 版 `CautionConfig.so` 验证通过。

## 兼容矩阵

| 相机基线 | 预期结果 |
|---|---|
| stock | `apply_patch.py` 接受，输出 `47cea9e2…98d73` |
| stock + FTP 图标字节 | 自动接受，输出 `6f7c719f…4b82f`（与作者实机最终文件哈希一致） |
| LUT only | 与 stock 相同，因 LUT 不改 `/usr/lib/viewUnified2.so` |
| 5GHz only | 与 stock 相同，CautionConfig 5GHz 版符号集不变 |
| LUT + 5GHz | 与 stock 相同，上述两项均与补丁地址/符号无冲突 |
| 已打 Min SS（含或不含 FTP 图标） | `apply_patch.py` 报告 `already_patched`，不重复写入 |

## 风险与边界

- 目前**只在离线静态层面**完成兼容性审计；仍需真机冷启动/菜单/实拍回归验证。
- 补丁中的备用数组 `0xb8a89c` 原属于页面 `0xd043d4`（原条目为 DriveMode/FlashMode/FlashComp/RedEyeReduction/FocusMode/AfAreaContrastdetectAF）。该页面不在 ZV-1 当前 12 页主菜单表 `0xb8f744` 中；作者笔记称该槽位数组无人引用。若某个未公开模式也引用该页面，其条目会被一并改写为曝光菜单条目——这是该静态补丁方案的边界。
- 写入必须在相机上原位定点写、写前断言原字节、写后整文件哈希核对，并保持 `/usr` 只读挂载；不要整文件覆盖正在映射的共享库。
