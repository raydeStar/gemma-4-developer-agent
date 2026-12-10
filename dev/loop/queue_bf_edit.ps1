# Local GPU queue: bf-edit (bf-tools36 v2 + edit_file reliability lines) mechanism check.
# Compare edit_file failure rate and outcomes against bf-tools36 v2's existing runs on the same panels.
Set-Location "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp"
$cf = Get-Content dev\loop\panels\coinflip8.txt | Where-Object { $_ }
$p1 = Get-Content dev\loop\panels\fresh63-part1.txt | Where-Object { $_ }
$plan = @(
    @("bf-edit", "ts25-h0213-ot-bf-edit-coinflip8-r1", $cf, "21:30"),
    @("bf-edit", "ts25-h0213-ot-bf-edit-coinflip8-r2", $cf, "21:45"),
    @("bf-edit", "ts25-h0213-ot-bf-edit-fresh63-p1", $p1, "21:30")
)
foreach ($p in $plan) {
    if ((Get-Date) -gt [datetime]::ParseExact($p[3], "HH:mm", $null)) { "skipped $($p[1]): past $($p[3])"; continue }
    "starting $($p[1]) at $(Get-Date -Format HH:mm)"
    $t = $p[2]
    & .\.venv-kaggle\Scripts\python.exe -u dev\loop\run_local.py --time-scale 2.5 --bundle "submissions/$($p[0])" --label $p[1] @t
}
"queue done at $(Get-Date -Format HH:mm)"
