# Start a local GPU queue only when allowed and possible: waits for a start time (owner's GPU hand-over), starts Docker
# Desktop if its engine is down, waits until the GPU has < 4 GB in use (the launcher's own limit), then runs the queue.
# Gives up (without running) at the deadline. Usage:
#   & .\dev\loop\wait_then_queue.ps1 -Start "08:00" -Deadline "10:00" -Queue ".\dev\loop\queue_fresh63_p3.ps1"
param([string]$Start = "08:00", [string]$Deadline = "10:00", [string]$Queue = ".\dev\loop\queue_fresh63_p3.ps1")
Set-Location "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp"
$startAt = [datetime]::ParseExact($Start, "HH:mm", $null)
$deadlineAt = [datetime]::ParseExact($Deadline, "HH:mm", $null)
while ((Get-Date) -lt $startAt) { Start-Sleep -Seconds 30 }
"$(Get-Date -Format HH:mm) start time reached"

docker version --format '{{.Server.Version}}' 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    "$(Get-Date -Format HH:mm) Docker engine down; starting Docker Desktop"
    Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    do {
        Start-Sleep -Seconds 15
        docker version --format '{{.Server.Version}}' 2>$null | Out-Null
    } until ($LASTEXITCODE -eq 0 -or (Get-Date) -gt $deadlineAt)
    if ($LASTEXITCODE -ne 0) { "$(Get-Date -Format HH:mm) Docker still down at the deadline; not running"; exit 1 }
    "$(Get-Date -Format HH:mm) Docker engine up"
}

while ($true) {
    $used = [int](nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits).Trim()
    if ($used -lt 4096) { break }
    if ((Get-Date) -gt $deadlineAt) { "$(Get-Date -Format HH:mm) GPU still has $used MiB in use at the deadline; not running"; exit 1 }
    "$(Get-Date -Format HH:mm) GPU has $used MiB in use; waiting"
    Start-Sleep -Seconds 120
}
"$(Get-Date -Format HH:mm) GPU free; starting $Queue"
& $Queue
