param(
    [switch]$StartDashboard,
    [switch]$SkipReportingData,
    [string]$PythonPath
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$BasePython = $null
$BasePythonArgs = @()
if (-not [string]::IsNullOrWhiteSpace($PythonPath)) {
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "Python executable was not found: $PythonPath"
    }
    $BasePython = (Resolve-Path -LiteralPath $PythonPath).Path
}
else {
    $PythonCommand = Get-Command py -ErrorAction SilentlyContinue
    if ($PythonCommand) {
        try {
            & $PythonCommand.Source -3 -c 'import sys; print(sys.version_info >= (3, 12))' *> $null
            if ($LASTEXITCODE -eq 0) {
                $BasePython = $PythonCommand.Source
                $BasePythonArgs = @('-3')
            }
        }
        catch { }
    }
    if (-not $BasePython) {
        $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if ($PythonCommand) {
            try {
                & $PythonCommand.Source -c 'import sys; print(sys.version_info >= (3, 12))' *> $null
                if ($LASTEXITCODE -eq 0) { $BasePython = $PythonCommand.Source }
            }
            catch { }
        }
    }
    if (-not $BasePython) {
        throw 'Python 3.12 or newer is required. Install the Python launcher or pass -PythonPath with its executable path.'
    }
}

Push-Location $ProjectRoot
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        & $BasePython @BasePythonArgs -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv.' }
    }
    $Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    $version = & $Python -c 'import sys; print(sys.version_info >= (3,12))'
    if ($version -ne 'True') { throw 'Python 3.12 or newer is required by this project.' }
    & $Python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    if (-not $SkipReportingData) {
        & $Python -m src.reporting_remediation --pq06-corrections
        if ($LASTEXITCODE -ne 0) { throw 'Private reporting data setup failed; review the quality result and logs.' }
        & $Python -m src.budget_warehouse
        if ($LASTEXITCODE -ne 0) { throw 'PQ-10 budget warehouse setup failed.' }
    }
    if ($StartDashboard) { & $Python -m src.local_dashboard }
    else { Write-Output 'Setup complete. Start the dashboard with .venv\Scripts\python.exe -m src.local_dashboard.' }
} finally {
    Pop-Location
}
