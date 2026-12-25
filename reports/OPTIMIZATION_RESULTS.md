# 优化结果与变体记录

## 已实施的真实改动（均在克隆实例上）

### 克隆布局

- 原始实例 index 0：`J:\MuMuPlayer\vms\MuMuPlayer-15.0-0`，未修改配置；冷备份见 `backup/original_instance`。
- `mumu-lite-baseline`（index 2，ADB 16448）：原始实例克隆，4 GB，用于对照测试。
- `mumu-lite-candidate`（index 3，ADB 16480）：Lite 候选，实际修改如下：
  1. Guest RAM 4 GB → 3 GB → **2 GB**（`mumu-cli setting --vmindex 3 --key performance_mem.custom`，允许离散值 2/3/4 GB，2.5 GB 不在 MuMu 允许列表 `mem setting not found in list`）。
  2. `customer_config.json` 开启 `memory_optimization=1` / `memory_optimization_opened=true`。
  3. 禁用确认无用的预装包（`pm disable-user --user 0`，可逆）：
     `com.mumu.store`、`com.mumu.acc`、`com.sohu.inputmethod.sogou.chuizi`、`com.android.gallery3d`、`com.android.camera2`、`com.android.chromium`、`com.android.providers.calendar`、`com.android.wallpaper`、`com.android.wallpapercropper`、`com.netease.mumu.cloner`、`com.android.localtransport`。
     `app.lawnchair` 曾禁用，因 FallbackHome 替代且 Home 行为异常已恢复启用；`com.android.bluetooth` 原本已禁用。
  4. 保持：分辨率 2560×1440 / 360 dpi、60 FPS、Vulkan、RTX 4070、ARM64 Native Bridge 全部不变。
  5. 未执行：`pm clear`、游戏私有数据清理、游戏二进制/完整性修改、Native Bridge 删除、Root。

### 指标对比

| 指标 | 原始基线（index 0，4 GB） | 克隆 2 对照（4 GB） | 候选 3 GB | 候选 2 GB（当前 Lite） | 变化（原始→Lite） |
|---|---|---|---|---|---|
| Guest MemTotal | 4,026,920 KB | 4,026,936 KB | 3,063,100 KB | 2,033,980 KB | −1,992,940 KB（−49.5%） |
| Guest MemAvailable（主界面） | 1,062,507 KB | 1,251,404–1,287,868 KB | 542,296–543,124 KB | 250,116–277,716 KB | −约 0.8 GB（同时禁用服务） |
| Guest Swap 使用 | 0 | 0 | 0 | 约 0.74 GB / 8 GB | 2 GB 档开始使用 swap |
| 游戏 PSS | 2,034,471 KB | 1,704,672–1,768,387 KB | 1,627,823–1,699,804 KB | 1,601,780–1,620,737 KB | −约 0.4 GB |
| 游戏 RSS | 2,166,020 KB | — | 1,724–1,794 MB | 1,334,664 KB（部分换出） | — |
| Host MuMuNxDevice Working Set | 2,553.0 MB | 3,346–3,373 MB | 3,430–3,443 MB | 2,651–2,670 MB | +约 100 MB（WS 受共享显存/缓存口径影响） |
| Host MuMuNxDevice Private Bytes | 5,406.7 MB | 5,252–5,328 MB | 4,159–4,188 MB | 3,127.8–3,173.8 MB | **−2,279 MB（−42%）** |
| Host MuMu 进程组 Private Bytes | 5,827.3 MB | 5,647–5,723 MB | 4,558.7–4,584.5 MB | 3,521.6–3,567.4 MB | **−2,306 MB（−40%）** |
| Host MuMu 进程组 Working Set | 2,616.8 MB | 3,346–3,373 MB | 3,430–3,443 MB | 2,651–2,670 MB | 基本持平 |
| MAA 截图方式/耗时 | ADB RawWithGzip 约 405 ms | ADB 255–282 ms | MumuExtras 24–32 ms | MumuExtras 18–25 ms | 约 12–15× 加速 |
| MAA 触控 | MaaTouch | MaaTouch | MumuExtras（ready） | MumuExtras（ready） | 增强可用 |
| 冷启动（MAA StartUp） | 未单独冷启 | 57.03/62.77/56.08 s | 70.42/99.15 s | 64.98 s | 可接受 |
| 截图分辨率 | 2560×1440 | 2560×1440 | 2560×1440 | 2560×1440 | 保持不变 |
| 游戏崩溃/OOM | 无 | 无（游戏未崩） | 0 crash | 0 crash | 稳定 |

说明：Windows “Working Set” 包含共享/显存映射且受修剪影响，波动大；Private Bytes（提交内存）更能反映实际 RAM 占用。2 GB 档在稳定态使用约 0.74 GB swap，`MemAvailable` 约 250 MB；3 GB 档无 swap、`MemAvailable` 约 543 MB，作为保守回退档保留命令（见 FINAL_RECOMMENDATION）。

### 失败/未达成项

- **2.5 GB**：MuMu 内存选项列表不支持 2.5（仅 0.75/1/1.5/1.75/2/3/4/5…），CLI 返回 `mem setting not found in list`。
- **VDI compact**：`VBoxManage modifymedium disk <clone3 data.vdi> --compact` 返回 `VERR_FILE_IO_ERROR`（0.2 s）；对副本/关闭主程序后仍失败，并对小 VDI 副本触发 `RPC_S_SERVER_UNAVAILABLE`（VBoxSVC 崩溃）。`/system/xbin/fstrim /data` 以 shell(uid 2000) 运行 `can't open '/data'`，无 Root 不能 TRIM。clone 3 `data.vdi` 保持 26,414,299,648 B，未 resize、未改 Header、未 sethduuid。
- **Native Bridge 精简**：游戏仅 ARM64 库且系统仅装 ARM64 Houdini，无可删冗余项；未修改。
- **30 分钟 soak / 后台保活**：按用户要求停止继续长时间测试；脚本已就绪。

## 2026-12-26 后续变更（用户确认）

- 已按用户要求删除 index 0（原始实例）、index 1（Android 12）、index 2（baseline clone）；当前仅保留 index 3 `mumu-lite-candidate`（2 GB，ADB 16480）。原始实例恢复依赖 `backup/original_instance` 与 `backup/original_export/*.mumudata`（均保留并校验通过）。
- 当前候选稳定态：MemTotal 2,033,980 KB，MemAvailable 约 235–278 MB，Swap 8 GB 中约 0.75 GB 已用（`/dev/block/sdb2` 磁盘 swap），游戏 PSS 约 1.60 GB，MuMuNxDevice Private 约 3.13–3.18 GB。
- 百度网盘：本机无现成可用 CLI（rclone 无百度后端）；已下载 BaiduPCS-Go v4.0.2 至 `G:\MuMuLite\tools\BaiduPCS-Go`，未登录；`scripts/upload_baidu.ps1` 已准备，登录后可上传小型交付包。
- GitHub：仓库已推送至 https://github.com/KiritoFD/mumu-lite-optimization （私有仓库，仅含脚本/报告/清单，不含大文件与凭据）。

## 最终档位更新（用户要求：切回 3 GB，避免硬限制逼系统 SWAP）

- 已关闭候选并设置 `performance_mem.custom=3.000000` 后重启；`memory_optimization=1` 保持开启。
- 3 GB 实测（主界面）：`MemTotal=3,063,100 KB`，`MemAvailable=518,204–529,468 KB`，`SwapTotal=8,388,604 KB`、`SwapFree=8,388,604 KB`（**Swap 使用 0**），`/proc/swaps` 无换出活动；`ota.vdi` 回到 6,291,456 B。
- 游戏主进程 PSS 1,699,506 KB / RSS 1,784,136 KB；MAA 主界面 3 次匹配、截图 20 ms、2560×1440、0 crash；冷启动 69.41 s。
- Host `MuMuNxDevice` Private 4,148.7 MB（原始 5,406.7 MB，约省 1.26 GB）；MuMu 进程组 Private 4,555.9 MB（原始 5,827.3 MB，约省 1.27 GB）；`MuMuNxDevice` WS 3,372.4 MB。
- 3 GB 空闲 20 秒磁盘采样：Guest sdb2（swap）读写 0 KB/s；`/data` 读 292 KB/s、写 12 KB/s；Host MuMuNxDevice 写 12.5 KB/s（读 1.65 MB/s 为采样时加载活动）。不再持续写 swap。
- 结论：最终保留 3 GB + 已禁用预装服务 + MuMu 内存优化；2 GB 仅作为已实测的激进档位记录（依赖 0.75 GB swap，不推荐日常）。
