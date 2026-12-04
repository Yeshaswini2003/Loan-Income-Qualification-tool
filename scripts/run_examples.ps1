$ErrorActionPreference = "Stop"
Get-ChildItem "examples/*.json" | ForEach-Object {
    Write-Host "=== $($_.Name) ==="
    python -m income_tool.cli --input $_.FullName
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
