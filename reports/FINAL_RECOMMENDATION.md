# 最终结论与建议

## 9 个必答问题

1. **明日方舟运行在哪种 ABI？是否使用 ARM Native Bridge？**
   仅含 `arm64-v8a` 与 `armeabi-v7a` 原生库，无 x86/x86_64；安装为 `primaryCpuAbi=arm64-v8a`。因此运行在 ARM64 Native Bridge 上：`ro.dalvik.vm.native.bridge=libnb.so`，`libnb.so` 加载 `/system/lib64/libhoudini.so`（Houdini ARM64）。系统没有 ARM32 转译，`abilist32=x86`。

2. **Native Bridge 实际内存成本？哪些可移除？**
   转译器加载进游戏进程，不是独立常驻进程；游戏 PSS 中 `.so mmap` 约 0.14–0.24 GB、Native Heap 约 0.26–0.32 GB 包含转译运行开销。系统只安装了 ARM64 转译，无可安全移除的冗余 ABI 组件；主库不可删。

3. **最终保留哪些转译组件，为什么？**
   保留 `libnb.so`、`libhoudini.so`、`/system/lib64/arm64` 与 `/system/lib64/houdini/arm64`、`libnativebridge_lazy.so`。原因：游戏 ARM64-only，删除任何一项都会破坏启动/兼容性；无可证明未使用的转译组件。

4. **MAA 哪种截图/触控最稳定、开销最低？**
   MuMu 截图增强（MumuExtras）最快：18–32 ms，对比 ADB 255–405 ms；配合 MuMu 触控增强（`touch=true`，`MumuExtras`）在 MuMu 6.8.22 上可用且延迟低。若某些场景增强不可用，回退 ADB RawWithGzip + MaaTouch。

5. **最终 Guest RAM 配置？高分辨率和日常 MAA 是否稳定？**
   Lite 候选当前设为 **2 GB**（4 GB→3 GB→2 GB；2.5 GB 不被 MuMu 允许列表支持）。2560×1440/360 dpi/60 FPS 保持；冷启动、主界面识别、增强截图/触控均通过，0 crash；2 GB 稳定态使用约 0.74 GB swap、MemAvailable 约 250 MB。若运行战斗/肉鸽等重负载出现卡顿或 OOM，回退到 **3 GB**（已验证无 swap、MemAvailable 约 543 MB）。

6. **Host 物理内存实际节省多少？**
   以 Private Bytes 计：MuMuNxDevice 5,406.7 MB → 3,127.8 MB（约 **−2.28 GB**）；MuMu 进程组 5,827.3 MB → 3,521.6 MB（约 **−2.31 GB**）。Working Set 口径基本持平（2.55→2.65 GB，受共享显存/缓存影响）。

7. **动态 VDI 实际释放多少磁盘空间？**
   0。`VBoxManage modifymedium --compact` 在此 MuMu 7.2.4 fork 上失败（`VERR_FILE_IO_ERROR` / VBoxSVC `RPC_S_SERVER_UNAVAILABLE`），shell 无权限 `fstrim /data`。未修改 VDI 容量/Header。

8. **明日方舟哪些资源可独立恢复？哪些依赖完整 data.vdi？**
   - 可独立恢复：`backup/game_export/apk/base.apk`（完整单 APK，可重装游戏程序）；`/sdcard/Android/data/com.hypergryph.arknights` 外部资源（Bundles/il2cpp/cache，17.82 GiB，清单见 `manifests/game_export_manifest.csv`）。
   - 依赖完整 `data.vdi`：`/data/user/0/com.hypergryph.arknights` 私有数据/账号状态（shell 不可读，未单独导出）；完整环境恢复使用 `backup/original_instance` 或 `.mumudata`。

9. **最终实例如何恢复/继续使用 MAA？**
   - 回滚/恢复：见 `rollback/ROLLBACK.md`（原始实例从未修改；克隆 3 可删除重建，或用 `backup/original_instance` / `mumu-cli import` 恢复）。
   - 日常使用候选：`mumu-cli control --vmindex 3 launch`，ADB `127.0.0.1:16480`；MAA 截图增强/触控增强用 `scripts/maa_connect.ps1` / `maa_run_scenario.ps1`（或把 MAA GUI 连接配置设为 MuMuEmulator12、路径 `J:\MuMuPlayer`、地址 `127.0.0.1:16480` 并启用截图增强+触控增强）。

## 图形 API（Vulkan / OpenGL）影响说明

- 当前 Host 渲染为 **Vulkan**（`renderer_mode=vk`、`platform=vk`、强制 RTX 4070）；Guest 游戏实际创建的是 **OpenGL ES 上下文**（`dumpsys gpu`: `createdGlesContext=1`、`createdVulkanDevice=0`），即 游戏 GLES → MuMu Host Vulkan → NVIDIA 驱动。
- 图形 API 主要影响 GPU 显存/驱动开销、Host CPU 提交开销、帧率和兼容性，对 Guest Android 内存（游戏 PSS/RAM）影响很小；本次内存下降来自 Guest RAM 配额与预装服务，而非图形 API。
- RTX 4070 + 2560×1440@60 下 Vulkan 是当前合理默认（CPU 开销低、多线程好）；DirectX(D3D11) 可能在某些驱动/场景显存口径略有差异，OpenGL 后端通常效率更低；MuMu 6.8 可用 Host 后端只有 directx/vulkan，没有独立 “OpenGL” Host 选项（OpenGL ES 是游戏侧 API）。按 spec 不切换软件渲染，建议保持 Vulkan。

## 后续可选（需用户授权）

- 运行 30 分钟 soak 与用户日常 MAA 安全子集任务，确认 2 GB 档在长时间/战斗场景稳定；不稳定则切 3 GB。
- 如需进一步减 Host 内存，可在确认 MuMu 截图/触控增强可替代后关闭 MAA GUI 常驻（约 70–80 MB）。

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
