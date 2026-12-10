# bf-edit on fresh63 part 2 (where bf-tools36 v2 lost 41/140 edit_file calls = 29%): the fairest test of the edit lines.
Set-Location "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp"
$p2 = Get-Content dev\loop\panels\fresh63-part2.txt | Where-Object { $_ }
if ((Get-Date) -gt [datetime]::ParseExact("21:30", "HH:mm", $null)) { "skipped: past 21:30"; exit }
"starting ts25-h0213-ot-bf-edit-fresh63-p2 at $(Get-Date -Format HH:mm)"
& .\.venv-kaggle\Scripts\python.exe -u dev\loop\run_local.py --time-scale 2.5 --bundle "submissions/bf-edit" --label "ts25-h0213-ot-bf-edit-fresh63-p2" @p2
"queue done at $(Get-Date -Format HH:mm)"
