# Local GPU queue: bf-tools36 v2 vs bf-verifyskill4 on fresh63 part 3 (completes the fresh63 comparison; p1+p2 were
# 11/42 each on 2026-10-09). Each run is ~65 min. Needs the GPU free (the launcher refuses if it is busy).
# Run from PowerShell:  & .\dev\loop\queue_fresh63_p3.ps1
Set-Location "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp"
$p3 = Get-Content dev\loop\panels\fresh63-part3.txt | Where-Object { $_ }
# bundle, label, tasks, latest start (HH:mm, 24 h; skip a run that would start later)
$plan = @(
    @("bf-tools36", "ts25-h0213-ot-bf-tools36v2-fresh63-p3", $p3, "21:30"),
    @("bf-verifyskill4", "ts25-h0213-ot-bf-verifyskill4-fresh63-p3", $p3, "22:30")
)
foreach ($p in $plan) {
    if ((Get-Date) -gt [datetime]::ParseExact($p[3], "HH:mm", $null)) { "skipped $($p[1]): past $($p[3])"; continue }
    "starting $($p[1]) at $(Get-Date -Format HH:mm)"
    $t = $p[2]
    & .\.venv-kaggle\Scripts\python.exe -u dev\loop\run_local.py --time-scale 2.5 --bundle "submissions/$($p[0])" --label $p[1] @t
}
"queue done at $(Get-Date -Format HH:mm)"
