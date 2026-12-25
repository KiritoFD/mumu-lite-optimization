param([string]$Serial = "127.0.0.1:16480", [string]$OutFile = "")
$adb = "J:\MuMuPlayer\nx_main\adb.exe"
$pkg = "com.hypergryph.arknights"
& $adb connect $Serial | Out-Null
$gpid = (& $adb -s $Serial shell "pidof $pkg" 2>&1 | Out-String).Trim()
$data = [ordered]@{
  timestamp = (Get-Date).ToString("s")
  serial = $Serial
  game_pid = $gpid
  meminfo = (& $adb -s $Serial shell "cat /proc/meminfo" 2>&1 | Out-String)
  display = (& $adb -s $Serial shell "wm size; wm density" 2>&1 | Out-String)
  df_data = (& $adb -s $Serial shell "df -h /data" 2>&1 | Out-String)
  game_meminfo = if ($gpid) { (& $adb -s $Serial shell "dumpsys meminfo $gpid" 2>&1 | Out-String) } else { "" }
  total_meminfo = (& $adb -s $Serial shell "dumpsys meminfo" 2>&1 | Out-String)
  disabled_packages = (& $adb -s $Serial shell "pm list packages -d" 2>&1 | Out-String)
}
$json = $data | ConvertTo-Json -Depth 4
if ($OutFile) { $json | Set-Content -Encoding utf8 $OutFile } else { $json }
