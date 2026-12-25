# 2 GB 候选实例：内存构成与磁盘 I/O 实测（2026-12-26）

测试条件：`mumu-lite-candidate`（index 3，2 GB，ADB 127.0.0.1:16480），游戏停在主界面，30 秒采样（`scripts/measure_disk_io.py`）。

## 1. 2 GB 里不是“全是明日方舟”

Guest `MemTotal = 2,033,980 KB`（约 1.94 GiB），稳定态：

| 组成 | PSS | 说明 |
|---|---:|---|
| 游戏主进程 `com.hypergryph.arknights` | 1,621,286 KB（1.55 GiB） | 其中 Swap PSS 362,407 KB（约 354 MiB 被换出）；RSS 1,322,328 KB |
| 游戏推送进程 `:pushcore` | 92,828 KB（约 91 MiB） | 游戏附带进程 |
| Android 系统/服务（system_server、systemui、launcher、permissioncontroller、media、phone、keychain、ext.services、networkstack 等） | 约 460–500 MB | `dumpsys meminfo` 总 Used PSS 2,171,138 KB − 游戏 1,621,286 − pushcore 92,828 ≈ 457 MB |
| 合计需求 | 约 2.17 GB | 超过 2 GB 物理 RAM 的部分约 0.75 GB 通过 swap 承接 |

- 结论：**2 GB 中约 1.62 GB 是游戏主进程（其中约 0.35 GB 被换出），约 0.09 GB 是 pushcore，约 0.46 GB 是 Android 系统与预装服务**。不是全部都是明日方舟本体开销。
- 如果希望游戏完整驻留、不依赖 swap，应使用 3 GB 档（游戏 PSS ~1.63 GB + 系统 ~0.5 GB + 余量 ~0.5 GB，Swap 使用 0）。

## 2. 磁盘读写实测（主界面空闲 30 秒平均）

| 指标 | 实测 |
|---|---:|
| Host `MuMuNxDevice` 读 | 442.5 KB/s |
| Host `MuMuNxDevice` 写 | 1,009.4 KB/s |
| Guest swap 读入（sdb2） | 50.8 KB/s（383 pages / 30 s） |
| Guest swap 写出（sdb2） | 273.8 KB/s（2064 pages / 30 s） |
| Guest `/data` 读（sdc3） | 58.9 KB/s |
| Guest `/data` 写（sdc3） | 553.1 KB/s |
| Guest swap 分区 I/O 利用率 | 0.5% |
| Guest `/data` I/O 利用率 | 0.3% |
| Host 物理盘（J:/H: 所在 Disk1） | 读约 1.2 MB/s，写约 2.0 MB/s |
| Windows 全盘 `% Disk Time` / 队列 | 0–2% / 0 |

- 空闲时**不剧烈**：只是 2 GB 档持续产生约 0.27 MB/s 的 swap 写出和约 0.55 MB/s 的 `/data` 写入，磁盘利用率很低。
- 但副作用明确：swap 分区是 `ota.vdi`（sdb2，8 GB），使用 2 GB 档后 **`ota.vdi` 从 6.3 MB 增长到约 814.7 MB**（约 777 MB，主要是 swap 内容），swap 已用约 750 MB。
- 游戏加载/战斗/切换场景时内存峰值会更高，swap 读写会同步上升；若关注长期磁盘写入量或重负载稳定性，3 GB 档更合适（空闲 swap 读写为 0，`ota.vdi` 保持约 6 MB）。
- `data.vdi` 在测试期间保持 26,414,299,648 B 不变。

## 3. 建议

- 轻量日常/挂机、能接受约 0.75 GB swap：保持 2 GB。
- 需要更稳的战斗/肉鸽/长时间运行：切 3 GB：
  `J:\MuMuPlayer\nx_main\mumu-cli.exe setting --vmindex 3 --key performance_mem.custom --value 3.000000`

## 最终档位更新（用户要求：切回 3 GB，避免硬限制逼系统 SWAP）

- 已关闭候选并设置 `performance_mem.custom=3.000000` 后重启；`memory_optimization=1` 保持开启。
- 3 GB 实测（主界面）：`MemTotal=3,063,100 KB`，`MemAvailable=518,204–529,468 KB`，`SwapTotal=8,388,604 KB`、`SwapFree=8,388,604 KB`（**Swap 使用 0**），`/proc/swaps` 无换出活动；`ota.vdi` 回到 6,291,456 B。
- 游戏主进程 PSS 1,699,506 KB / RSS 1,784,136 KB；MAA 主界面 3 次匹配、截图 20 ms、2560×1440、0 crash；冷启动 69.41 s。
- Host `MuMuNxDevice` Private 4,148.7 MB（原始 5,406.7 MB，约省 1.26 GB）；MuMu 进程组 Private 4,555.9 MB（原始 5,827.3 MB，约省 1.27 GB）；`MuMuNxDevice` WS 3,372.4 MB。
- 3 GB 空闲 20 秒磁盘采样：Guest sdb2（swap）读写 0 KB/s；`/data` 读 292 KB/s、写 12 KB/s；Host MuMuNxDevice 写 12.5 KB/s（读 1.65 MB/s 为采样时加载活动）。不再持续写 swap。
- 结论：最终保留 3 GB + 已禁用预装服务 + MuMu 内存优化；2 GB 仅作为已实测的激进档位记录（依赖 0.75 GB swap，不推荐日常）。
