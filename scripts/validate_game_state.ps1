param([string]$Address = "127.0.0.1:16480", [int]$MumuIndex = 3, [string]$Extras = "screenshot_touch", [string]$TouchMode = "MumuExtras")
$adb = "J:\MuMuPlayer\nx_main\adb.exe"
& $adb connect $Address | Out-Null
$pkg = "com.hypergryph.arknights"
$gpid = (& $adb -s $Address shell "pidof $pkg" 2>&1 | Out-String).Trim()
if (-not $gpid) { throw "FAIL: game process not running" }
$top = (& $adb -s $Address shell "dumpsys activity activities | grep -m1 topResumedActivity" 2>&1 | Out-String).Trim()
$shotPath = "G:\MuMuLite\work\validate_game_state.png"
cmd /c "`"$adb`" -s $Address exec-out screencap -p > `"$shotPath`""
Add-Type -AssemblyName System.Drawing
$img = [System.Drawing.Image]::FromFile($shotPath)
$w = $img.Width; $h = $img.Height; $img.Dispose()
if ($w -ne 2560 -or $h -ne 1440) { throw "FAIL: unexpected resolution ${w}x${h}" }
$env:PYTHONIOENCODING = "utf-8"
$ev = "G:\MuMuLite\work\validate_events.jsonl"
$out = python "G:\MuMuLite\scripts\maa_core_harness.py" --address $Address --mumu-index $MumuIndex --extras $Extras --touch-mode $TouchMode --task StartUp --event-log $ev 2>&1 | Out-String
$completed = $out -match "task=StartUp done=True"
$match = (Get-Content $ev -Raw) -match "SwitchTheme@ToggleSettingsMenu"
if (-not ($completed -and $match)) { throw "FAIL: MAA did not recognize main screen" }
"PASS: pid=$gpid top=$top screenshot=${w}x${h} MAA main-screen recognition OK"
