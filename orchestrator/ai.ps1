[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Remaining
)

$script = Join-Path $PSScriptRoot "ai_router.py"
& python $script @Remaining
exit $LASTEXITCODE
