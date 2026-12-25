# MAA 自动化工具链与测试

## 1. 获取与版本

| 组件 | 版本 | 位置 | 校验 |
|---|---|---|---|
| MAA Windows x64 | v6.23.5 | `G:\MuMuLite\maa\MAA` | 官方 GitHub Release `MAA-v6.23.5-win-x64.zip`，SHA-256 `2E23909B91A0ABA7A1105727D06CD13CC208B0DB74655A80834F0AA818DF725B` |
| maa-cli | v0.7.9 | `G:\MuMuLite\maa\maa-cli\maa.exe` | 官方 Release `maa_cli-v0.7.9-x86_64-pc-windows-msvc.zip`，SHA-256 `E86FB6A83715F7F8DB357B3D5396A5EAC77B1F1B175995C42A60CF0684A1CD57` |
| MaaCore / 资源 | v6.23.5 | `G:\MuMuLite\maa\data\lib`、`resource` | `maa install stable`（官方通道） |
| MaaFramework | v6.0.0 源码 + win-x86_64 发行包 | `G:\MuMuLite\maa\MaaFramework\source`、`release` | 官方 Release/源码包，下载哈希见 `work/downloads/downloads_sha256.csv` |

- 未改动用户原有 `F:\10_Tools\MAA-v6.16.2-win-x64` 配置。
- MAA 配置隔离：`MAA_CONFIG_DIR=G:\MuMuLite\maa\config`、`MAA_DATA_DIR=G:\MuMuLite\maa\data`、`MAA_CACHE_DIR=G:\MuMuLite\maa\cache`。

## 2. 连接与截图/触控

- ADB：`J:\MuMuPlayer\nx_main\adb.exe`；实例端口：index 0 = 16384，index 2 = 16448，index 3 = 16480（MuMu 6.x 公式 `(port-16384)/32`）。
- 客户端类型：Official（包名 `com.hypergryph.arknights`，国服）。
- maa-cli profile：`G:\MuMuLite\maa\config\profiles\default.toml`（原始实例 16384），`candidate.toml`（候选 16480）。
- **MuMu 截图增强 / 触控增强**：maa-cli 0.7.9 未暴露 `AsstSetConnectionExtras`，因此用 `scripts/maa_core_harness.py`（Python ctypes 调用官方 MaaCore.dll C API）传入 extras：
  `{"path":"J:\\MuMuPlayer","index":3,"touch":true,"client_type":"Official"}`，连接配置 `MuMuEmulator12`，触控 `MumuExtras`。
- 实测日志确认：`Successfully loaded MuMu external renderer library from J:\MuMuPlayer\nx_device/15.0/shell/sdk/external_renderer_ipc`，`MuMu extras input[input_enabled_=1] [input_available_=1]`，`MuMu extras input is ready`，最快截图 `MumuExtras`。
- 对比（克隆 2，2560×1440）：
  - 默认 ADB 截图（MaaTouch）：255 / 282 / 256 ms（三次）；MaaCore 选 RawWithGzip，约 405 ms（原始实例基线）。
  - MuMu 截图增强：18 / 20 / 18 ms（三次），约快 12–15 倍；日志 ScreencapCost avg 22–32 ms。
- 截图增强输出经 `AsstGetImage` 预览缓存为 1280×720（半分辨率预览），实际识别/ADB 截图为 2560×1440；MAA 日志 `ResolutionInfo {"width":2560,"height":1440}`。

## 3. Harness 脚本

```
G:\MuMuLite\scripts\
  discover_mumu.ps1            发现实例/端口/路径
  collect_guest_metrics.ps1    采集 Guest MemAvailable/PSS/df/显示/禁用包
  collect_host_metrics.ps1     采集 MuMu 进程组 WS/Private、Host 可用内存
  maa_connect.ps1              MAA 连接 + 截图测试（增强/普通可选）
  maa_screenshot_test.ps1      S0 截图测试（3 次）
  maa_run_scenario.ps1         S1/S2/S3/S6/S7 场景执行（cold_start/recognize/soak/closedown）
  run_ab_matrix.ps1            矩阵入口
  validate_game_state.ps1      校验游戏进程、2560×1440、MAA 主界面识别
  maa_core_harness.py          官方 MaaCore C API 驱动器（支持 MuMu Extras）
  run_ab_matrix.py             场景/指标/日志归档执行器
```

每次运行生成 `work/runs/<run_id>/`：`result.json`、`events*.jsonl`、`asst.log`、`harness_stdout.txt`、前后截图 `pre.png/post.png/adb_post.png`。

## 4. 已执行的场景与结果

- S0 截图测试：通过（B0 255–282 ms；B1 18–20 ms；B5 候选 18–23 ms，2560×1440）。
- S1 冷启动（force-stop 后 MAA StartUp 启动到主界面，主界面模板 `SwitchTheme@ToggleSettingsMenu` 3 次匹配）：
  - B0 克隆 2 / 4 GB / ADB+MaaTouch：57.03 / 62.77 / 56.08 s（均值 58.6 s），3/3 通过。
  - 克隆 2 / 4 GB / 增强截图+触控：80.24 s，通过。
  - B3 候选 / 3 GB / 增强截图+触控：70.42 s、99.15 s，2/2 通过，主界面 3 次匹配。
  - B5 候选 / 2 GB / 增强截图+触控：64.98 s，通过，主界面 3 次匹配，0 crash。
- S3 主界面识别（已在主界面时 StartUp 走 StartAtHome，单次高置信度匹配 0.9969 + TaskChainCompleted）：通过（候选 2 GB）。
- 低风险任务边界：未运行消耗理智/招募/信用/源石的任务；S4/S5 需用户明确授权后执行。`closedown` 场景已提供脚本。
- 30 分钟稳定运行/后台保活：脚本 `maa_run_scenario.ps1 -Scenario soak -SoakMinutes 30` 已提供；本次交付前未完整跑完 30 分钟（按用户要求停止继续长时间测试），已记录冷启动+识别+多次截图链路稳定。
