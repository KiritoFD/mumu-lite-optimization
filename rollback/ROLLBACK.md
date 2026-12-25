# 回滚指南

## 原则

- 原始实例 index 0（`J:\MuMuPlayer\vms\MuMuPlayer-15.0-0`）从未修改配置/系统，始终可作为只读基准；其冷备份在 `G:\MuMuLite\backup\original_instance`。
- 所有实验改动仅在克隆 `mumu-lite-baseline`（index 2）与 `mumu-lite-candidate`（index 3）上。

## 1. 候选实例配置回滚（无需重装）

1. 关闭候选：`J:\MuMuPlayer\nx_main\mumu-cli.exe control --vmindex 3 shutdown`
2. 恢复 3 GB（保守档）：`mumu-cli setting --vmindex 3 --key performance_mem.custom --value 3.000000`
3. 恢复 4 GB：`... --value 4.000000`
4. 恢复预装包（在候选运行时通过 ADB `127.0.0.1:16480`）：
   ```
   adb -s 127.0.0.1:16480 shell pm enable com.mumu.store
   adb -s 127.0.0.1:16480 shell pm enable com.mumu.acc
   adb -s 127.0.0.1:16480 shell pm enable com.sohu.inputmethod.sogou.chuizi
   adb -s 127.0.0.1:16480 shell pm enable com.android.gallery3d
   adb -s 127.0.0.1:16480 shell pm enable com.android.camera2
   adb -s 127.0.0.1:16480 shell pm enable com.android.chromium
   adb -s 127.0.0.1:16480 shell pm enable com.android.providers.calendar
   adb -s 127.0.0.1:16480 shell pm enable com.android.wallpaper
   adb -s 127.0.0.1:16480 shell pm enable com.android.wallpapercropper
   adb -s 127.0.0.1:16480 shell pm enable com.netease.mumu.cloner
   adb -s 127.0.0.1:16480 shell pm enable com.android.localtransport
   ```
5. 恢复 memory_optimization：候选关闭后用 `G:\MuMuLite\work\candidate_customer_config_before.json` 覆盖 `J:\MuMuPlayer\vms\MuMuPlayer-15.0-3\configs\customer_config.json`。

## 2. 删除并重建克隆

```
J:\MuMuPlayer\nx_main\mumu-cli.exe delete --vmindex 3
J:\MuMuPlayer\nx_main\mumu-cli.exe clone --vmindex 0 --number 1
J:\MuMuPlayer\nx_main\mumu-cli.exe rename --vmindex 3 --name mumu-lite-candidate
```

## 3. 从备份恢复原始实例

- 方式 A（官方导入）：关闭 MuMu 后，`mumu-cli import --path G:\MuMuLite\backup\original_export\MuMuPlayer-15.0-0-original.mumudata`（导入为新实例，不影响原 index 0）。
- 方式 B（冷备份）：关闭所有 MuMu VM，退出 MuMu 主程序，将 `G:\MuMuLite\backup\original_instance\vms\MuMuPlayer-15.0-0` 复制回 `J:\MuMuPlayer\vms\MuMuPlayer-15.0-0`（或到新目录后通过 MuMu 注册），Android 15 base 文件在 `backup\original_instance\nx_device\15.0\vms\MuMuPlayer-15.0-base`。
- 备份校验：`manifests/original_backup_sha256.csv`（16 个关键文件源/备份 SHA-256 全部一致）。
- 游戏独立备份：APK `backup\game_export\apk\base.apk`；外部资源 `backup\game_export\Android_data\com.hypergryph.arknights`。私有数据/账号状态仅在完整 `data.vdi` / `.mumudata` 中，不能仅靠 APK+外部资源恢复。

## 4. MAA

- 未修改 `F:\10_Tools\MAA-v6.16.2-win-x64`；项目内 MAA/maa-cli 位于 `G:\MuMuLite\maa`，可直接删除目录回滚。
- 候选 MAA 配置在 `G:\MuMuLite\maa\config\profiles\candidate.toml`。
