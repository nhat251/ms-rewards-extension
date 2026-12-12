param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$FarmerArgs
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FarmerScript = Join-Path $ScriptDir "ms_rewards_farmer.py"
$GuiScript = Join-Path $ScriptDir "ms_rewards_gui.py"
$RequirementsFile = Join-Path $ScriptDir "requirements.txt"
$VenvDir = Join-Path $env:LOCALAPPDATA "ms-rewards-venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$VenvPythonw = Join-Path $VenvDir "Scripts\pythonw.exe"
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
    Write-Host "Dang mo giao dien MS Rewards Auto Farmer..."
    if (Test-Path $VenvPythonw) {
        Start-Process -FilePath $VenvPythonw -ArgumentList "`"$GuiScript`"" -WorkingDirectory $env:USERPROFILE
        exit 0
    }
    $ErrorActionPreference = "Continue"
    & $VenvPython $GuiScript
    exit $LASTEXITCODE
}

$CliArgs = @($FarmerArgs | Where-Object { $_ -ne "--cli" })
Write-Host "Dang chay CLI: $VenvPython $FarmerScript $($CliArgs -join ' ')"
$ErrorActionPreference = "Continue"
& $VenvPython $FarmerScript @CliArgs
exit $LASTEXITCODE
