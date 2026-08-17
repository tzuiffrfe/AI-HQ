$v = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'state.txt') -Raw).Trim(); if ($v -ne 'after') { Write-Error "state=$v"; exit 1 }; Write-Output 'VALIDATION_OK'
