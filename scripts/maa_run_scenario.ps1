param(
  [Parameter(Mandatory=$true)][ValidateSet("screenshot_test","cold_start","recognize","closedown","soak")][string]$Scenario,
  [string]$Address = "127.0.0.1:16480",
  [int]$MumuIndex = 3,
  [ValidateSet("none","screenshot","screenshot_touch")][string]$Extras = "screenshot_touch",
  [string]$TouchMode = "MumuExtras",
  [string]$Variant = "candidate",
  [int]$Repeat = 1,
  [double]$SoakMinutes = 30,
  [string]$RunId = ""
)
$env:PYTHONIOENCODING = "utf-8"
$args2 = @("G:\MuMuLite\scripts\run_ab_matrix.py", "--variant", $Variant, "--address", $Address, "--mumu-index", "$MumuIndex", "--extras", $Extras, "--scenario", $Scenario, "--repeat", "$Repeat")
if ($TouchMode) { $args2 += @("--touch-mode", $TouchMode) }
if ($RunId) { $args2 += @("--run-id", $RunId) }
if ($Scenario -eq "soak") { $args2 += @("--soak-minutes", "$SoakMinutes") }
python @args2
