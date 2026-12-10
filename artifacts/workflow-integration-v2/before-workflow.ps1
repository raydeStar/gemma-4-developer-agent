param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$WorkflowArguments
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$toolRoot = $env:AGENT_WORKFLOW_TOOLS
if ([string]::IsNullOrWhiteSpace($toolRoot)) {
    $toolRoot = Join-Path $env:USERPROFILE 'Source\Repos\agent-workflow-tools'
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
