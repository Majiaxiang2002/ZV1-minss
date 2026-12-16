# 归属、署名与改动说明 / Attribution and Changes

## 原始 Min SS 研究与作者

本项目的 Min SS 解锁思路、目标文件指纹和验收方法来自以下公开笔记：

- **项目**：`Shangjin-Xiao/zv1-minss-ftp-unlock-notes`
- **链接**：https://github.com/Shangjin-Xiao/zv1-minss-ftp-unlock-notes
- **关键文档**：`README.md`、`docs/technical-notes.md`、`docs/technical-notes_EN.md`、`docs/evidence.md`
- **许可**：作者在该仓库 README 中声明文档以 **CC BY 4.0** 发布
- **作者公开的关键信息**：
  - 原厂 `viewUnified2.so` SHA-256：`6df626f5…a840e`
  - Min SS-only 目标 SHA-256：`47cea9e2…98d73`
  - 叠加 FTP 图标后的最终文件 SHA-256：`6f7c719f…4b82f`
  - 核心机制：借用一处无人引用的菜单槽位数组，补上一条重定位并修改计数
  - 最终曝光页 6 项顺序：曝光补偿 / ISO / Min SS / ND / 测光 / 人脸优先
  - 值列表 26 项，以及 A 档 + ISO AUTO 的实拍验收方法

**Min SS 解锁思路的最初发现与实机验证归原作者所有。** 本项目不是该想法的首次提出者，也不声称拥有其发现权。

## 本仓库新增的工作（Changes）

在遵守原作者 CC BY 4.0 署名要求的前提下，本仓库是**独立复现、工程化打包与兼容性验证**，新增内容包括：

1. 独立定位并复现出精确的 **8 个改动点 / 13 个差异字节**（`manifest.json`），且目标哈希与原作者公开指纹逐字节一致；
2. 证明叠加 ZAKE-Z 公开的 1 字节 FTP 图标后，文件哈希与原作者实机最终文件 `6f7c719f…4b82f` 完全一致；
3. 纯 Python 标准库离线补丁/验证工具（`tools/apply_patch.py`、`tools/verify_candidate.py`、`tools/elfcheck.py`）；
4. 相机端 ARM 原位写入/回滚辅助程序（`camera/minss_write.s`、`minss_patch.arm`、`minss_restore.arm`）及 Unicorn 模拟测试；
5. Windows/Linux 主机端一键检查/安装/回滚入口（`install.ps1`、`install.sh`、`tools/minss_installer.py`），包括自动备份、写前校验、写后整文件校验、`/usr` 只读恢复、Windows 临时 WinUSB 驱动恢复与清理；
6. 与 **ZV1-Custom LUT** 及 **5GHz Wi-Fi** 改动的静态兼容性审计（`docs/COMPATIBILITY.md`、`docs/audit.json`），并在装有 LUT + 5GHz 的 ZV-1 2.01 实机上完成 Min SS 菜单、值列表、AE 实拍及 LUT/5GHz 回归验证；
7. 安全门禁：未知固件/未知文件哈希拒绝执行，支持 stock 与已有 FTP 图标基线，提供反向回滚工具。

## 修改/衍生关系声明（CC BY 4.0）

- 原作：Shangjin-Xiao 的 `zv1-minss-ftp-unlock-notes` 文档与其中的 Min SS 研究记录；
- 本仓库：基于原作公开信息进行的独立二进制复现与工具化实现，属于对原作的改编/衍生工程包；
- 本仓库未复制原仓库的文档正文，仅引用其公开指纹、结论和链接；
- 所有对原作的署名和许可说明保留在本文件与 `THIRD_PARTY_NOTICES.md` 中。

## 其他第三方与致谢

- **ZAKE-Z / `sony-zv1-ftp-unlock`**：FTP 图标字节 `0x791a84: 03→07` 的公开补丁数据来源（本包仅用于可选的基线兼容说明，不包含 FTP 引擎库）。
- **MaxDYF / `ZV1-Custom`**：LUT + 5GHz 叠加环境与兼容性审计对象；感谢其公开的安装与研究工作。
- **ma1co / `Sony-PMCA-RE`**（MIT）：用于 Sony USB 服务会话的主机端代码，见 `vendor/Sony-PMCA-RE/LICENSE.txt`。
- **pbatard / `libwdi`**：Windows 临时 WinUSB 驱动安装工具 `wdi-simple.exe` 的来源（见 `vendor/wdi/README.md`）。

## 无隶属关系与无固件分发

本项目与 Sony、Shangjin-Xiao、ZAKE-Z、MaxDYF 均无隶属、合作或背书关系。本仓库**不包含也不分发任何 Sony 固件、系统库或修改后的二进制系统文件**；使用者必须自行提供/操作其合法持有的设备。
