# ZV-1 2.01 ISO AUTO Min. SS 补丁（可复现离线包）

面向 **Sony ZV-1（ILCE-ZV1）固件 2.01 / `29114_04.2021031701`** 的原生「ISO AUTO 最小速度」解锁补丁。

本仓库**不包含索尼固件/系统库文件**，只包含：

- 可机读补丁清单 `manifest.json`（8 个改动点、共 13 个差异字节）
- 纯 Python 标准库离线补丁与验证工具
- 相机端原地写 ARM 辅助程序（`camera/minss_patch.arm` / `minss_restore.arm`）及汇编源码
- 只读状态检测脚本 `camera/check_state.sh`
- 静态兼容性审计 `docs/COMPATIBILITY.md`

> 本项目是基于 `Shangjin-Xiao/zv1-minss-ftp-unlock-notes` 公开笔记的**独立复现、可复现打包与 ZV1-Custom 兼容性验证**，不是 Min SS 解锁思路的最初发现者；完整署名与改动说明见 [`ATTRIBUTION.md`](ATTRIBUTION.md) 和 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。本仓库不包含任何 Sony 固件/系统库文件。

## 0. 一键安装/检查（推荐）

### Windows

先让相机开机并以 USB 大容量存储模式连接电脑（关闭 Sony 软件），然后在本仓库目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 review
powershell -ExecutionPolicy Bypass -File .\install.ps1 apply
# 回滚：
powershell -ExecutionPolicy Bypass -File .\install.ps1 restore
```

脚本会自动：

1. 请求一次管理员权限；
2. 在本地 `.venv` 创建 Python 环境并安装 `requirements.txt` 依赖；
3. 临时把相机 USB 设备切到 WinUSB（仅 `0C1A/0336`，使用 `vendor/wdi/x64/wdi-simple.exe`）；
4. 进入 Sony 服务会话，执行只读复查 / 备份 / 13 字节原位补丁 / 整文件哈希校验；
5. 恢复 Windows 驱动为 `USBSTOR`，清理临时驱动包和自签证书。

`apply` / `restore` 默认会要求输入 `YES` 确认；自动化可加 `-Yes`。`review` 仅只读检查（但仍需临时切换 WinUSB 才能进入服务会话）。

### Linux / macOS

```bash
./install.sh review
./install.sh apply
./install.sh restore
```

需要 Python 3.10+ 和可访问相机的 USB 权限；首次运行会自动创建 `.venv` 并安装依赖。

### 运行产物

- 每次运行在 `runs/<时间>-<动作>/` 下保存 `state.json`、`terminal.bin` 和写入前完整备份 `viewUnified2.before.so`；
- `runs/` 已被 `.gitignore` 忽略，不会提交到仓库。

## 1. 补丁指纹

| 状态 | `viewUnified2.so` SHA-256 |
|---|---|
| 原厂 stock | `6df626f5ea17970ddd48aeca52eeb924d119b22b8ed491ee643c907b033a840e` |
| 原厂 + FTP 图标字节 | `44e67a527157c44a71f89aa526cbe09f248e3437a7a4326e2ab2e79e627f6e96` |
| **Min SS** | **`47cea9e2da31dfce7a2e0955f2dc8725df77f47f348829692f319659aea98d73`** |
| Min SS + FTP 图标字节 | `6f7c719f8d3828c690843c326b564fbd33f8c95e4f624421f59f61989c54b82f` |

FTP 图标字节是 ZAKE-Z 公开补丁中的 `0x791a84: 0x03 → 0x07`，与 Min SS 的 13 字节完全无关、互不重叠，因此本工具自动兼容已有 FTP 图标字节的 `viewUnified2.so`。

## 2. 改动内容

补丁只触碰 `/usr/lib/viewUnified2.so` 一个文件：

1. 将曝光页构造调用 `0x002f2fdc` 处的 children 字面量从 `0x89d858` 改为 `0x897e60`，运行时即 `0x00b90294 → 0x00b8a89c`（借用一处未被主菜单使用的备用 6 槽位数组）。
2. 将曝光页构造计数立即数 `0x002f2a2c` 从 `5` 改为 `6`。
3. 将备用数组 `0x00b8a89c` 的 6 条 `CmnViewSettingNodeRoot` 重定位符号依次改为：
   - `ExposureCompensation`（曝光补偿）
   - `ISOSensitivity`（ISO）
   - `ISO_Auto_Min_Shutter_Speed_Menu`（ISO AUTO 最小速度）
   - `NDFilter`（ND 滤镜）
   - `MeteringMode`（测光模式）
   - `FaceDetectionInMulti`（人脸优先）

最终曝光页（第 7/12 页）为：**曝光补偿 / ISO / Min SS / ND / 测光 / 人脸优先**，共 6 项；Min SS 值列表与原厂 AE 快门下限逻辑均已存在于固件中。

完整 8 个差异点见 `manifest.json`。

## 3. 离线生成与验证（不需要连接相机）

要求 Python 3.10+，无第三方依赖。

```bash
python tools/apply_patch.py \
  --input /path/to/viewUnified2.so \
  --output /path/to/viewUnified2.minss.so

python tools/verify_candidate.py \
  --stock /path/to/viewUnified2.so \
  --candidate /path/to/viewUnified2.minss.so \
  --caution /path/to/CautionConfig.so
```

预期输出：

- 生成文件 SHA-256 = `47cea9e2…98d73`（若输入含 FTP 图标字节则为 `6f7c719f…4b82f`）
- `verify_candidate.py` 输出 `VERIFIED`，并确认：
  - 差异恰好 8 处 / 13 字节
  - `.dynsym`、`.dynstr`、`.dynamic`、`DT_NEEDED` 不变
  - 曝光页 `0xd0ca70` 的 children 解析到 `0xb8a89c`，count = 6
  - 6 个槽位重定位符号顺序正确
  - `CautionConfig.so`（原厂或 5GHz 版）导出全部 6 个符号

工具拒绝未知哈希的输入文件；已是 Min SS 状态则只报告 `already_patched`，不重复写。

## 4. 相机端原地写入（高风险步骤，仅在确认后执行）

> 警告：修改系统共享库可能导致保修失效、数据丢失或变砖；ZV-1 无已验证的 BootROM 救砖通道。请先完成整机/目标文件备份并自行承担风险。**不要在相机运行时整文件覆盖或截断 `viewUnified2.so`。**

`camera/check_state.sh` 是只读检查，先运行它确认相机状态：

```sh
sh /tmp_network/check_state.sh
```

确认以下前提后再写入：

- `/version.txt` = `29114_04.2021031701`
- `/usr/lib/viewUnified2.so` 哈希为 stock 或 stock+FTP 图标基线
- `/usr` 当前为只读挂载；先通过你使用的服务会话工具把整个 `viewUnified2.so` 备份到主机并校验 SHA-256
- 已确认目标型号/固件；LUT 与 5GHz 状态可由脚本报告，本补丁与两者静态兼容

写入流程（通过 root 服务会话执行；主机上传对应 `.arm` 到 `/tmp_network` 并校验 `camera/helpers.json` 中的 SHA-256）：

```sh
# 1) 写前备份由主机完成（本包不提供自动备份）
# 2) 将辅助程序上传到 RAM：/tmp_network/minss_patch.arm
chmod 700 /tmp_network/minss_patch.arm
mount -o remount,rw /usr
/tmp_network/minss_patch.arm
RC=$?
if [ "$RC" -ne 0 ]; then
  mount -o remount,ro /usr
  echo "helper failed: $RC"
  exit 1
fi
/bin/busybox sync
/bin/busybox sha256sum /usr/lib/viewUnified2.so
mount -o remount,ro /usr
```

辅助程序会先读出并逐字节校验 **全部 8 处旧字节**，全部匹配后才写入；每写一处 `fsync`，最后再逐字节回读校验；正常退出码为 `0`。主机应再读取整个文件确认 SHA-256 等于目标值（无 FTP 图标为 `47cea9e2…98d73`，有 FTP 图标为 `6f7c719f…4b82f`），并确认 `/usr` 已恢复只读、文件 inode 未变。

写入完成后正常重启即可（作者记录无需清除 WBI；若你的机器 WBI 已被此前 LUT 流程失效化，也不会阻碍新文件生效）。

### 回滚

使用 `camera/minss_restore.arm`（同样先校验全部 8 处新字节再写回旧字节），流程相同；写回后整文件哈希应恢复为 stock（或 stock+FTP 图标），`/usr` 恢复只读并重启。

## 5. 真机验收清单

- 曝光菜单第 7/12 页显示 **6 项**：曝光补偿 / ISO / ISO AUTO 最小速度 / ND 滤镜 / 测光模式 / 人脸优先
- Min SS 值列表共 **26 项**：5 个相对档（SLOWER/SLOW/STD/FAST/FASTER）+ 1/32000 至 1/4 固定档
- A 档 + ISO AUTO 实拍：设置 1/500 与 1/125 两档下限，回放确认快门不低于下限且 ISO 联动补偿
- 回归：LUT 菜单/JPEG、5GHz Wi-Fi 菜单与手机传输仍正常
- 若异常：立即用 `minss_restore.arm` 写回并重启；不要整文件覆盖正在运行的库

## 6. 兼容性与边界

详见 `docs/COMPATIBILITY.md`。要点：

- LUT `libzvc_preload.so` 对 `viewUnified2.so` 的运行期 hook 站点（`0x7f4d30`、`0x7f572c`、`0xa6ea30` 等）与 Min SS 改动位置无重叠，LUT 的站点原字节校验不受影响。
- 5GHz 只改 `CautionConfig.so` 的 1 字节 `0xcafb00: 15→0b`，导出符号集不变。
- 备用槽位数组 `0xb8a89c` 原属于未出现在当前 12 页主菜单表的页面 `0xd043d4`；本方案与作者原方案一致，依赖该数组未被其他可见菜单使用这一前提。

## 7. 开发自测

```bash
# 可选：需要 unicorn + pyelftools，仅用于验证 ARM 写入辅助程序
python tests/test_helpers.py
```

10 个模拟场景覆盖：正常前向/回滚、打开/寻址/读/旧字节不匹配、短写、fsync 失败、回读校验失败。当前全部通过。

## 8. 致谢与许可

- 补丁原理与目标指纹来自 `Shangjin-Xiao/zv1-minss-ftp-unlock-notes` 的实机验证记录；本仓库为独立推导并复现精确 13 字节差异的离线可复现包。
- FTP 图标字节来自 `ZAKE-Z/sony-zv1-ftp-unlock` 公开补丁数据。
- 本仓库不包含也不分发任何 Sony 固件或系统库文件。
