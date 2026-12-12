param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$FarmerArgs
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FarmerScript = Join-Path $ScriptDir "ms_rewards_farmer.py"
$RequirementsFile = Join-Path $ScriptDir "requirements.txt"
$VenvDir = Join-Path $env:LOCALAPPDATA "ms-rewards-venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$SeleniumPkg = Join-Path $VenvDir "Lib\site-packages\selenium"

if (-not (Test-Path $VenvPython)) {
    Write-Host "Dang tao moi truong Python tai: $VenvDir"
    $ErrorActionPreference = "Continue"
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -m venv $VenvDir
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv $VenvDir
    } else {
        Write-Error "Khong tim thay Python tren Windows. Hay cai Python 3.10+ truoc."
        exit 1
    }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $ErrorActionPreference = "Stop"
}

if (-not (Test-Path $SeleniumPkg)) {
    Write-Host "Dang cai dat selenium..."
    $ErrorActionPreference = "Continue"
    & $VenvPython -m pip install -r $RequirementsFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $ErrorActionPreference = "Stop"
}

$env:PYTHONUTF8 = "1"

if (-not $FarmerArgs -or $FarmerArgs.Count -eq 0) {
    $FarmerArgs = @("--mode", "both", "--profiles", "1", "2", "3", "--searches", "40", "--interval", "3")
}

Write-Host "Dang chay: $VenvPython $FarmerScript $($FarmerArgs -join ' ')"
$ErrorActionPreference = "Continue"
& $VenvPython $FarmerScript @FarmerArgs
exit $LASTEXITCODE
