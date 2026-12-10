param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$WorkflowArguments
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$toolRoot = $env:AGENT_WORKFLOW_TOOLS
if ([string]::IsNullOrWhiteSpace($toolRoot)) {
    Write-Error 'CANNOT_RUN: set process-local AGENT_WORKFLOW_TOOLS to the reviewed tool checkout. No path shall be guessed.' -ErrorAction Continue
    exit 2
}
$tool = Join-Path $toolRoot 'workflow.py'
$python = Join-Path $repo '.venv-kaggle\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $tool -PathType Leaf) -or
    -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Error 'CANNOT_RUN: the workflow checkout or existing Python environment is missing. The butler cannot certify an absent tool.' -ErrorAction Continue
    exit 2
}
& $python $tool --root $repo --config dev/workflow.json @WorkflowArguments
exit $LASTEXITCODE
