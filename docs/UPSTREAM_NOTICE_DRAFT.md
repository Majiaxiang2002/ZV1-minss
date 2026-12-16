# 给原作者的说明草稿（可选）

> 这不是必须发送的内容；如果要在原作者仓库开 issue/讨论或发布时引用，可复制下面文字并把 `<你的 GitHub 仓库地址>` 替换为实际链接。发送前请自行确认内容与仓库地址。

## 中文版

你好 Shangjin-Xiao，

感谢你公开 ZV-1 的 Min SS / FTP 研究记录。你的 technical notes 给出了目标文件指纹、菜单项顺序、26 项值列表和 AE 验收方法，对后续复现帮助很大。

我在没有拿到你的写入参数的情况下，独立定位并复现了精确的 8 处 / 13 字节差异；补丁后 `viewUnified2.so` 的 SHA-256 为 `47cea9e2…98d73`，再叠加 ZAKE-Z 公开的 FTP 图标字节后得到 `6f7c719f…4b82f`，与你的记录一致。

在此基础上，我把它整理成了一个可复现的 GitHub 工程包：<你的 GitHub 仓库地址>，包括离线补丁/校验脚本、相机端原位写入/回滚辅助程序、Windows/Linux 一键检查/安装入口，以及和 ZV1-Custom LUT、5GHz Wi-Fi 改动的兼容性审计。我还在装有 ZV1-Custom LUT + 5GHz 的 ZV-1 2.01 上实机验证通过。

README 和 ATTRIBUTION 中已明确写明：Min SS 解锁思路与原始指纹来自你的 `zv1-minss-ftp-unlock-notes`（CC BY 4.0），本仓库只是独立复现、工程化打包和兼容性验证，不包含任何 Sony 固件或系统库文件。

再次感谢你的公开记录。

## English version

Hi Shangjin-Xiao,

Thank you for publishing your ZV-1 Min SS / FTP research notes. The technical notes (fingerprints, menu order, 26-item value list, and AE verification method) were very helpful.

Without access to your write parameters, I independently derived the exact 8-hunk / 13-byte diff. The patched `viewUnified2.so` SHA-256 is `47cea9e2…98d73`, and with the public ZAKE-Z FTP icon byte it matches your final file `6f7c719f…4b82f`.

I packaged the result into a reproducible repository: <your GitHub repository URL>, including offline patch/verification tools, camera-side in-place write/restore helpers, one-command Windows/Linux review/install entrypoints, and a compatibility audit against ZV1-Custom LUT + 5GHz Wi-Fi. I also verified it on a real ZV-1 2.01 with ZV1-Custom LUT + 5GHz installed.

The README and ATTRIBUTION clearly credit your `zv1-minss-ftp-unlock-notes` (CC BY 4.0) as the original research/fingerprint source; this repository is an independent reproduction, packaging, and compatibility validation, and contains no Sony firmware or system libraries.

Thanks again for sharing your notes.
