$ErrorActionPreference = "Stop"
$invalidExamples = @("bad_test.json", "invalid_input.json")
$failed = $false
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = "python"
$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $python = (Resolve-Path $venvPython).Path
}
$examplesPath = Join-Path $repoRoot "examples"
Get-ChildItem (Join-Path $examplesPath "*.json") | Sort-Object Name | ForEach-Object {
    Write-Host "=== $($_.Name) ==="
    & $python -m income_tool.cli --input $_.FullName
    $expectedInvalid = $invalidExamples -contains $_.Name
    if ($expectedInvalid -and $LASTEXITCODE -ne 2) {
        Write-Host "ERROR: Expected validation exit code 2 for $($_.Name), got $LASTEXITCODE"
        $failed = $true
    } elseif (-not $expectedInvalid -and $LASTEXITCODE -ne 0) {
        Write-Host "ERROR: Expected exit code 0 for $($_.Name), got $LASTEXITCODE"
        $failed = $true
    }
}
if ($failed) { exit 1 }
