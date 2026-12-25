# Phase 3 Native Bridge / ABI 转译层专项审计

## 结论：情况 B（游戏只有 ARM 库，必须保留 ARM64 转译）

### 1. APK ABI 审计（`manifests/native_abi_inventory.csv`）

- `pm path` 仅返回单个 `base.apk`（2,000,165,682 B，无 split APK）。
- APK 内 ABI 目录：
  - `lib/arm64-v8a/`：26 个 `.so`，277,251,376 B；主要 `libil2cpp.so` 223,585,760 B、`libunity.so` 20,049,456 B、`libtersafe2.so` 6,771,976 B、`libbarhopper_v3.so` 4,946,720 B、`libtapsdkcore.so` 4,212,056 B。
  - `lib/armeabi-v7a/`：25 个 `.so`，243,991,196 B。
  - `lib/x86/`：0 个；`lib/x86_64/`：0 个。
- 安装后 `dumpsys package`：`primaryCpuAbi=arm64-v8a`、`secondaryCpuAbi=null`；`data/app/.../lib/` 下只有 `arm64/`。
- 游戏为 Unity IL2CPP（ARM64）+ 安全组件；无任何 x86/x86_64 原生库，**不可能走原生 x86_64 路径**。

### 2. Guest Native Bridge 识别

系统属性（原始实例）：

```
ro.dalvik.vm.native.bridge = libnb.so
ro.enable.native.bridge.exec = (空)
ro.vendor.enable.native.bridge.exec64 = 1
ro.product.cpu.abi = x86_64
ro.product.cpu.abilist = x86_64,arm64-v8a,x86
ro.product.cpu.abilist32 = x86
ro.product.cpu.abilist64 = x86_64,arm64-v8a
ro.zygote = zygote64_32
```

实际组件（只读检查 `/system/lib64`、`/system/lib`、`/system_ext`、`/product`、`/vendor`）：

- `/system/lib64/libnb.so`（19,152 B）：MuMu 的 Native Bridge 入口；字符串显示 `NativeBridgeItf`、`dlopen`、`libhoudini.so`、`/system/lib64/libhoudini.so`、`get_translator_library_name`，即 `libnb.so` 负责加载 Houdini 转译器。
- `/system/lib64/libhoudini.so`（9,656,096 B）。
- `/system/lib64/arm64/`（102 MB，`/dev/block/sda6` 挂载）与 `/system/lib64/houdini/arm64/`（102 MB）：ARM64 系统库；`/system/bin/houdini64`。
- `/system/lib64/libnativebridge_lazy.so`、`/system/lib64/arm64/libnativebridge.so`。
- **未发现 ARM32 转译组件**：`abilist32=x86`，无 `/system/lib/arm`，无 32 位 houdini；系统仅提供 ARM64 转译。

### 3. 运行时确认

- 游戏进程 `com.hypergryph.arknights` 以 `arm64-v8a` 启动；`dumpsys meminfo` 显示 `.so mmap` 约 230 MB、Native Heap 约 300 MB、TOTAL PSS 1.4–2.0 GB。
- `/proc/<pid>/maps`、`smaps_rollup` 对 shell 用户不可读（Permission denied），无法直接列出每个映射；但安装目录只有 `lib/arm64`、`primaryCpuAbi=arm64-v8a`、系统 Native Bridge=`libnb.so→libhoudini.so`，证据链一致。
- `libhoudini` 作为转译器被加载进应用进程（不是独立常驻进程）；`ps -A` 无 houdini 守护进程。

### 4. 精简结论

- 游戏没有 x86_64 库 → 不存在“切换到原生路径”的选项。
- 系统已只安装 ARM64 转译，没有多余的 ARM32 转译可删；`libnb.so/libhoudini.so/arm64 系统库` 是游戏运行的必要组件，删除会导致游戏无法启动（无法证明可删则保留）。
- 未修改 system.vdi / Native Bridge 属性；未尝试 Root 或绕过完整性检查。
- 因此 Native Bridge 侧“最小必要集合”= 现状（ARM64 Houdini + libnb.so），无可安全移除项；优化重点转向 Guest RAM、预装服务与 MAA 控制链路。
