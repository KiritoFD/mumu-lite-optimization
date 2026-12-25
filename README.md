# MuMu Android 15 / Arknights Lite 优化与 MAA 自动化（可复现项目）

本项目记录并脚本化了在 Windows 11 + MuMu 6.8.22.0（Android 15 / API 35 / x86_64）上，对《明日方舟》运行环境做 Native Bridge/ABI 审计、Guest RAM 与预装服务精简、MAA 自动化测试链搭建的完整过程。

> 仓库只包含脚本、报告、清单和小型配置，**不包含** VDI、APK、OBB/游戏资源、账号状态、截图或任何登录凭据。

## 结论速览

| 项目 | 原始基线 | Lite 候选（当前保留实例） |
|---|---|---|
| 实例 | index 0，4 GB | index 3 `mumu-lite-candidate`，**3 GB（最终，无 swap）** |
| 分辨率/帧率/渲染 | 2560×1440 / 60 FPS / Vulkan | 不变 |
| 游戏 ABI | `primaryCpuAbi=arm64-v8a` | 不变 |
| Native Bridge | `ro.dalvik.vm.native.bridge=libnb.so` → `libhoudini.so`（ARM64 only） | 保留（无可删冗余项） |
| Guest MemTotal | 4,026,920 KB | 3,063,100 KB（Swap 使用 0） |
| Host `MuMuNxDevice` Private Bytes | 5,406.7 MB | 4,148.7 MB（约 −1.26 GB） |
| Host MuMu 进程组 Private Bytes | 5,827.3 MB | 4,555.9 MB（约 −1.27 GB） |
| MAA 截图 | ADB RawWithGzip ~405 ms | MuMu 截图增强 `MumuExtras` 18–32 ms |
| MAA 触控 | MaaTouch | MuMu 触控增强 `MumuExtras`（ready） |
| 冷启动（MAA StartUp） | 克隆对照 56–63 s | 69.41 s（3 GB） |
| 游戏崩溃/OOM | 无 | 0 crash |

其他发现：

- 明日方舟 2.8.01 的单个 `base.apk` 只有 `arm64-v8a`（26 个 `.so`）和 `armeabi-v7a`（25 个 `.so`），**没有 x86/x86_64 原生库**，因此必须走 ARM64 Native Bridge；系统也只装了 ARM64 Houdini，无 ARM32 转译可删。
- MuMu 6.8 内存允许值为离散档位（0.75/1/1.5/1.75/2/3/4/5…），**不支持 2.5 GB**。
- 2 GB 档实测约使用 0.75 GB 磁盘 swap（`/dev/block/sdb2`）、`ota.vdi` 增长到约 815 MB；按用户要求已切回 **3 GB 最终档**：Swap 使用 0、`ota.vdi` 6.3 MB、`MemAvailable` 约 520 MB、`MuMuNxDevice` Private 约 4,149 MB，避免硬限制逼系统 swap。
- `VBoxManage modifymedium --compact` 在本机 MuMu 7.2.4 fork 上失败（`VERR_FILE_IO_ERROR`，副本触发 VBoxSVC `RPC_S_SERVER_UNAVAILABLE`）；shell 无权限 `fstrim /data`，VDI 未缩小。
- 图形 API：Host 使用 Vulkan，游戏实际创建 GLES 上下文（`createdGlesContext=1, createdVulkanDevice=0`）。图形 API 主要影响 GPU 显存/CPU/兼容性，对 Guest RAM 影响很小，保持 Vulkan。
- 按用户要求，原始 index 0、Android 12 index 1、baseline clone index 2 已删除；备份保留在 `G:\MuMuLite\backup`（冷备份 26.5 GiB + `.mumudata` 19.2 GB + APK/外部资源 19.7 GB）。

## 目录结构

```
reports/
  BASELINE.md                 基线审计
  TRANSLATION_LAYER_AUDIT.md  APK ABI / Native Bridge 专项审计
  MAA_AUTOMATION.md           MAA 工具链、Harness 与场景结果
  OPTIMIZATION_RESULTS.md     改动与前后指标
  FINAL_RECOMMENDATION.md     最终结论与 9 个必答问题
rollback/ROLLBACK.md          回滚与恢复步骤
scripts/
  discover_mumu.ps1           发现实例/端口
  collect_guest_metrics.ps1   Guest 指标
  collect_host_metrics.ps1    Host 指标
  maa_connect.ps1             MAA 连接 + 截图
  maa_screenshot_test.ps1     S0 截图测试
  maa_run_scenario.ps1        S1/S3/S6/S7 场景
  run_ab_matrix.ps1           矩阵入口
  validate_game_state.ps1     游戏状态校验
  maa_core_harness.py         官方 MaaCore C API 驱动器（支持 MuMu Extras）
  run_ab_matrix.py            场景执行与指标归档
  upload_baidu.ps1            百度网盘备份上传（需先登录 BaiduPCS-Go）
manifests/
  native_abi_inventory.csv    APK ABI 清单
  original_backup_sha256.csv  原始备份 SHA-256 校验
  game_export_manifest.csv    APK + 外部资源清单
  vdi_metadata.txt            VDI 元数据
maa/profiles/candidate.toml   候选实例 maa-cli profile
```

## 复现步骤（同机或按需改路径）

所有脚本默认工作根目录 `G:\MuMuLite`、MuMu 根目录 `J:\MuMuPlayer`、ADB `J:\MuMuPlayer\nx_main\adb.exe`、`VBoxManage` 为 `C:\Program Files\MuMuNxVBox\Hypervisor\VBoxManage.exe`。

1. **备份原始实例**：`mumu-cli export --vmindex 0 --dir <backup>\original_export --name original --zip`；关机后冷拷贝 `vms\<instance>` 与 `nx_device\15.0\vms\MuMuPlayer-15.0-base`；用 SHA-256 比对。
2. **导出游戏**：`adb pull base.apk` 与 `/sdcard/Android/data/com.hypergryph.arknights/files/Bundles`（跳过不可读 tombstone）。
3. **ABI 审计**：用 Python `zipfile` 检查 `lib/<abi>/`；`getprop ro.dalvik.vm.native.bridge` 与 `/system/lib64/libnb.so` 字符串确认 `libhoudini.so`。
4. **创建克隆**：`mumu-cli clone --vmindex 0 --number 1`，`mumu-cli rename --vmindex <idx> --name <name>`。
5. **设置 Guest RAM**：`mumu-cli setting --vmindex <idx> --key performance_mem.custom --value 2.000000`（3 GB 用 `3.000000`）。
6. **禁用预装服务**（候选实例运行时，可逆）：
   ```
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.mumu.store
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.mumu.acc
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.sohu.inputmethod.sogou.chuizi
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.gallery3d
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.camera2
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.chromium
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.providers.calendar
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.wallpaper
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.wallpapercropper
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.netease.mumu.cloner
   adb -s 127.0.0.1:16480 shell pm disable-user --user 0 com.android.localtransport
   ```
   不要禁用 `app.lawnchair`（会导致 FallbackHome 替代并破坏 Home 行为）。
7. **MAA 工具链**：下载官方 MAA v6.23.5、maa-cli v0.7.9；`maa install stable` 安装 MaaCore v6.23.5；MaaFramework v6.0.0 源码/发行包用于参考。
8. **运行测试**：
   ```
   powershell -File scripts\validate_game_state.ps1
   powershell -File scripts\maa_screenshot_test.ps1
   powershell -File scripts\maa_run_scenario.ps1 -Scenario cold_start
   powershell -File scripts\maa_run_scenario.ps1 -Scenario soak -SoakMinutes 30
   ```
   MuMu 截图/触控增强通过 `maa_core_harness.py` 调用 `AsstSetConnectionExtras("MuMuEmulator12", {"path":"J:\\MuMuPlayer","index":3,"touch":true,"client_type":"Official"})` 并设置触控 `MumuExtras`。

## 限制与注意

- 脚本中的实例 index/端口需按实际修改（index 3 → ADB 16480）。
- 不自动执行消耗理智/招募/信用/源石的任务；`Fight`/`Recruit`/`Mall` 等需用户授权。
- 2 GB 档依赖磁盘 swap，长时间/战斗稳定性建议再跑 30 分钟 soak；3 GB 档为保守档。
- 百度网盘 CLI：本机未预装可用 CLI，rclone 无百度后端；已放置 `BaiduPCS-Go v4.0.2`，但未登录（`who` uid=0）。登录后可运行 `scripts/upload_baidu.ps1` 上传小型交付包。
- 不包含任何账号密码、Cookie、BDUSS、IMEI、游戏私有数据或截图。
