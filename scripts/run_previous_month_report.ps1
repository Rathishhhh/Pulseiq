param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project virtual environment is missing: $Python"
}

$now = Get-Date
$reportMonth = (Get-Date -Year $now.Year -Month $now.Month -Day 1).AddMonths(-1).ToString('yyyy-MM')
$logDirectory = Join-Path $ProjectRoot 'data\logs\monthly_reports'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$logPath = Join-Path $logDirectory "report-$reportMonth.log"
$outputPath = Join-Path $logDirectory "PulseIQ_Monthly_Report_$reportMonth.xlsx"

Push-Location $ProjectRoot
try {
    "Refreshing private reporting generation for $reportMonth" | Tee-Object -FilePath $logPath
    $ErrorActionPreference = 'Continue'
    & $Python -u -m src.reporting_remediation --pq06-corrections *>&1 |
        ForEach-Object {
            $line = [string]$_
            if ($line -notmatch 'owner_token_file') { $line }
        } | Tee-Object -FilePath $logPath -Append
    $commandExitCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($commandExitCode -ne 0) {
        $message = "Reporting generation refresh failed with exit code $commandExitCode. See $logPath"
        $message | Tee-Object -FilePath $logPath -Append
        throw $message
    }

    $ErrorActionPreference = 'Continue'
    & $Python -u -m src.budget_warehouse *>&1 |
        Tee-Object -FilePath $logPath -Append
    $commandExitCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($commandExitCode -ne 0) {
        $message = "PQ-10 warehouse preparation failed with exit code $commandExitCode. See $logPath"
        $message | Tee-Object -FilePath $logPath -Append
        throw $message
    }

    $ErrorActionPreference = 'Continue'
    & $Python -u -m src.monthly_report --month $reportMonth --no-fixture --output $outputPath *>&1 |
        ForEach-Object { [string]$_ } | Tee-Object -FilePath $logPath -Append
    $commandExitCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($commandExitCode -ne 0) {
        $message = "Monthly report command failed with exit code $commandExitCode. See $logPath"
        $message | Tee-Object -FilePath $logPath -Append
        throw $message
    }
} finally {
    Pop-Location
}
