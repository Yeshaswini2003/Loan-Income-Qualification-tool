$ErrorActionPreference = "Stop"
$invalidExamples = @("invalid_input.json")
$failed = $false
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repoRoot
$python = "python"
$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $python = (Resolve-Path $venvPython).Path
}
$examplesPath = Join-Path $repoRoot "examples"
$outputPath = Join-Path $repoRoot "out\examples"
$null = New-Item -ItemType Directory -Path $outputPath -Force
$requiredExamples = @(
    "rental_haircut.json",
    "variable_income_share.json",
    "hourly_ot_no_history.json"
)
foreach ($example in $requiredExamples) {
    if (-not (Test-Path (Join-Path $examplesPath $example))) {
        Write-Host "ERROR: Required example is missing: $example"
        $failed = $true
    }
}

function Invoke-ReportExample {
    param(
        [string]$Name,
        [string]$HtmlPath,
        [int]$ExpectedExitCode,
        [string[]]$Arguments
    )

    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $commandOutput = & $python -m income_tool.cli @Arguments 2>&1
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    if ($exitCode -eq 2 -and $ExpectedExitCode -eq 2) {
        Write-Host "${Name}: INVALID (expected)"
        return
    }

    if ($exitCode -ne $ExpectedExitCode) {
        Write-Host "ERROR: ${Name} exited with $exitCode; expected $ExpectedExitCode"
        $commandOutput | ForEach-Object { Write-Host $_ }
        $script:failed = $true
        return
    }

    if (-not (Test-Path -LiteralPath $HtmlPath)) {
        Write-Host "ERROR: ${Name} did not create $HtmlPath"
        $script:failed = $true
        return
    }

    $confirmation = [regex]::Match(
        ($commandOutput -join [Environment]::NewLine),
        "Report written to .* \(Status: ([^)]+)\)"
    )
    if (-not $confirmation.Success) {
        Write-Host "ERROR: ${Name} did not print a report confirmation"
        $script:failed = $true
        return
    }
    Write-Host "${Name}: $($confirmation.Groups[1].Value)"
}

Get-ChildItem (Join-Path $examplesPath "*.json") | Sort-Object Name | ForEach-Object {
    $name = $_.Name
    $htmlPath = Join-Path $outputPath ($_.BaseName + ".html")
    $expectedExitCode = if ($invalidExamples -contains $name) { 2 } else { 0 }
    $arguments = @("--input", $_.FullName, "--html", $htmlPath)
    Invoke-ReportExample -Name $name -HtmlPath $htmlPath `
        -ExpectedExitCode $expectedExitCode -Arguments $arguments
}

$paystubPath = Join-Path $examplesPath "pdfs\paystub_jane_sample.pdf"
$w2Path = Join-Path $examplesPath "pdfs\w2_jane_sample.pdf"
$paystubHtml = Join-Path $outputPath "paystub_jane_sample.html"
Invoke-ReportExample -Name "paystub_jane_sample" -HtmlPath $paystubHtml `
    -ExpectedExitCode 0 -Arguments @("--pdf", $paystubPath, "--pdf", $w2Path, "--html", $paystubHtml)

$mismatchPdf = Join-Path $examplesPath "pdfs\paystub_mismatch.pdf"
$mismatchHtml = Join-Path $outputPath "paystub_mismatch.html"
Invoke-ReportExample -Name "paystub_mismatch" -HtmlPath $mismatchHtml `
    -ExpectedExitCode 0 -Arguments @("--pdf", $mismatchPdf, "--html", $mismatchHtml)

if ($failed) { exit 1 }
