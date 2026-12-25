# Phase 0 基线审计（2026-12-26）

## 1. Host 与磁盘

- OS：Windows 11，Build 26300，x64；RAM 32 GB（31.22 GB 可见）。
- GPU：NVIDIA GeForce RTX 4070 Laptop GPU 8 GB + AMD Radeon 610M。
- MuMu：6.8.22.0，Android 15 / API 35 / x86_64，安装目录 `J:\MuMuPlayer`。
- 物理盘：Disk0 NVMe（G: 600 GB 空闲 347 GB；L: 353 GB）；Disk1 NVMe（C:、H:/J: 410 GB 空闲 88 GB）；Disk2 USB（D:、F:、Z:）；Disk3 USB（E:、K:）。
- 工作根目录选在 `G:\MuMuLite`（与 `J:\MuMuPlayer` 不同物理分区，初始空闲 347.7 GB）。
- 原始实例 `J:\MuMuPlayer\vms\MuMuPlayer-15.0-0` 未修改；索引 1 是已有 Android 12 实例（未使用）。

## 2. 原始实例配置（index 0）

| 项 | 基线值 |
|---|---|
| 分辨率 / DPI | 2560×1440 / 360 dpi（物理屏 1440×2560，rotation 1） |
| 帧率 | 60 FPS（`max_frame_rate=60`，SurfaceFlinger 60.00） |
| Guest RAM / vCPU | 4.000000 GB / 4 核 |
| 渲染 | Host Vulkan（`renderer_mode=vk`，`render.mode.highperformance=Vulkan`，`platform=vk`），强制独显 RTX 4070 |
| GPU 型号字符串 | Adreno (TM) 530 |
| Android | 15 / API 35，zygote64_32，abilist `x86_64,arm64-v8a,x86`（32 位仅 x86） |
| 游戏 | com.hypergryph.arknights 2.8.01 (220)，targetSdk 35，`primaryCpuAbi=arm64-v8a`，`secondaryCpuAbi=null` |
| 游戏数据 | `/data` 126 GB 中已用约 20 GB；`/sdcard/Android/data/com.hypergryph.arknights` 约 18 GB（Bundles 19.07 GB 字节数） |

## 3. VDI 元数据（关机后复核）

| 文件 | UUID | Parent | 容量 | 实际文件 |
|---|---|---|---|---|
| 实例 `data.vdi` | 370df737-4065-fcbc-0002-000000000000 | base | 953749 MB | 26,409,056,768 B（24.60 GiB，25185 MiB） |
| base `system.vdi` | 370df737-4065-fcbc-0000-100000000000 | base | 2366 MB | 1,896,873,984 B（1.77 GiB） |
| base `data.vdi` | c3a955bd-5b4d-4c9d-a955-22001402c603 | base | 953749 MB | 95,042,048 B（0.089 GiB） |
| base `data-lite.vdi` | 46600cf6-e2ec-4b32-81f7-f4b9c7b376e0 | base | 953749 MB | 18,496,000 B |
| 实例 `ota.vdi` | 370df737-4065-fcbc-0001-000000000000 | base | 8259 MB | 6,291,456 B |

完整输出见 `manifests/vdi_metadata.txt`。原始实例 `data.vdi` 为动态 VDI、无父盘依赖、AllocationBlockSize=1 MiB。

## 4. 运行态基线（原始实例，游戏主界面）

- Guest `MemTotal` 4,026,920 KB，`MemAvailable` 1,062,507 KB，Swap 8,388,604 KB 未使用。
- 游戏进程 PSS 2,034,471 KB / RSS 2,166,020 KB；`pushcore` 进程 RSS 约 250 MB。
- Host 进程组（MuMuNxDevice + MuMuNxMain + MuMuNxService + MuMuNxSVC + CefViewWing + aria2）：Working Set 约 2,553 MB（Device 2,553 MB），Private Bytes 约 5,827 MB（Device 5,407 MB）。
- MAA v6.16.2 GUI 常驻 Working Set 约 76 MB。
- RTX 4070：`nvidia-smi` 系统级已用约 2,711 MiB（含其他应用）；MuMu GPU Dedicated 约 2.7 GB 级（计数器含共享/显存口径，详见 `work/baseline/gpu_*.txt`）。
- 截图：ADB `screencap -p` 为 2560×1440；MAA 识别分辨率 2560×1440。
- MAA 默认 ADB 截图实测（原始实例/克隆 2）：RawByNc 约 600 ms，RawWithGzip 约 405 ms，Encode 约 767 ms；最佳 RawWithGzip ~405 ms。MAA 触控默认 MaaTouch。
- 游戏 ABI/转译：见 `TRANSLATION_LAYER_AUDIT.md`。

## 5. 备份结果

- 冷备份：`backup/original_instance`（实例目录 + Android 15 base 目录 + configs 快照），26.51 GiB，62 文件。
- SHA-256 校验：`manifests/original_backup_sha256.csv`，16 个关键文件源/备份全部一致（包括 `data.vdi` 26,409,056,768 B）。
- `mumu-cli export --zip`：`backup/original_export/MuMuPlayer-15.0-0-original.mumudata`，19,243,129,293 B，`7za t` 校验 OK（解压 8 文件 26,409,354,035 B），SHA-256 `FA02BA16D296BF5F2A25FB2FB9221F7D622D3014DF41E27FDE8781F008BCEA39`。首次 CLI 返回超时但后台压缩继续完成，第二次导出后校验通过。
- 游戏独立导出：`backup/game_export/apk/base.apk`（2,000,165,682 B，SHA-256 `15edb3e1ea343a9149673f6d1d4bc902d2ccb9258cb942f6bea740756605a5ed`，单 APK 无 split）；外部数据 `backup/game_export/Android_data` 13,088 文件 17.82 GiB（Bundles/il2cpp/cache；tombstone 文件因权限未拉取）。清单 `manifests/game_export_manifest.csv`。
