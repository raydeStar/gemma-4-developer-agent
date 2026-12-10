# Check only our image in a disposable container; existing jobs keep their seats.
$ErrorActionPreference = 'Stop'
$reconRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$reconOutput = Join-Path $reconRoot 'official\setup'
$reconImage = 'swebench-sandbox:recon'
$reconInspection = docker.exe image inspect $reconImage
if ($LASTEXITCODE -ne 0) { throw 'The prepared sandbox image is missing.' }
$reconMetadata = ($reconInspection | ConvertFrom-Json)[0]
$reconContainerName = 'gemma4-recon-image-check-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
$reconCanary = docker.exe run --rm --pull never --name $reconContainerName --network none --memory 512m --cpus 1 --entrypoint /bin/bash $reconImage -lc 'set -e; python3 --version; git --version; python3 -m pytest --version; python3 -m pip freeze'
$reconExit = $LASTEXITCODE
if ($reconExit -ne 0) { throw "Sandbox canary failed with exit code $reconExit. No applause just yet." }
$reconReceipt = [ordered]@{
    checked_at = [DateTime]::UtcNow.ToString('o')
    image_tag = $reconImage
    image_id = $reconMetadata.Id
    created = $reconMetadata.Created
    os = $reconMetadata.Os
    architecture = $reconMetadata.Architecture
    image_size_bytes = $reconMetadata.Size
    canary_exit_code = $reconExit
    canary_output = @($reconCanary)
    scope = 'Basic tools and installed packages in our disposable network-disabled container only. No repository, evaluator, model, or existing container modified.'
}
$reconJson = $reconReceipt | ConvertTo-Json -Depth 5
$reconJson | Set-Content -LiteralPath (Join-Path $reconOutput 'sandbox-validation.json') -Encoding utf8
Write-Output $reconJson
Write-Output 'The sandbox has its cutlery. A passing repair remains to be demonstrated.'
