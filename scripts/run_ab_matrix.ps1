# A/B matrix helper. Original index 0 / clone 2 / candidate clone 3 must be started separately with mumu-cli.
param([string]$Mode = "candidate")
$env:PYTHONIOENCODING = "utf-8"
$py = "G:\MuMuLite\scripts\run_ab_matrix.py"
if ($Mode -eq "baseline") {
  python $py --variant B0_clone2_4GB_adb_maatouch --address 127.0.0.1:16448 --mumu-index 2 --extras none --touch-mode maatouch --scenario cold_start --repeat 3
  python $py --variant B1_clone2_4GB_enhanced_shot --address 127.0.0.1:16448 --mumu-index 2 --extras screenshot --touch-mode maatouch --scenario screenshot_test
} elseif ($Mode -eq "candidate") {
  python $py --variant B3_candidate_3GB_enhanced_touch --address 127.0.0.1:16480 --mumu-index 3 --extras screenshot_touch --touch-mode MumuExtras --scenario cold_start --repeat 3
  python $py --variant B3_candidate_3GB_enhanced_touch --address 127.0.0.1:16480 --mumu-index 3 --extras screenshot_touch --touch-mode MumuExtras --scenario recognize
} elseif ($Mode -eq "soak") {
  python $py --variant candidate_soak --address 127.0.0.1:16480 --mumu-index 3 --extras screenshot_touch --touch-mode MumuExtras --scenario soak --soak-minutes 30
}
