$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$GuiScript = Join-Path $ScriptDir "ms_rewards_gui.py"
$RequirementsFile = Join-Path $ScriptDir "requirements.txt"
$VenvDir = Join-Path $env:LOCALAPPDATA "ms-rewards-venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$SeleniumPkg = Join-Path $VenvDir "Lib\site-packages\selenium"
$PyInstallerPkg = Join-Path $VenvDir "Lib\site-packages\PyInstaller"
$BuildWorkDir = Join-Path $env:LOCALAPPDATA "ms-rewards-build"
$DistDir = Join-Path $env:USERPROFILE "Desktop"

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

if (-not (Test-Path $PyInstallerPkg)) {
    Write-Host "Dang cai dat pyinstaller..."
    $ErrorActionPreference = "Continue"
    & $VenvPython -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $ErrorActionPreference = "Stop"
}

Write-Host "Dang dong goi MS Rewards Farmer.exe ra Desktop..."
$ErrorActionPreference = "Continue"
& $VenvPython -m PyInstaller `
    --noconfirm `
    --onefile `
    --windowed `
    --name "MS Rewards Farmer" `
    --paths $ScriptDir `
    --hidden-import ms_rewards_farmer `
    --collect-all selenium `
    --collect-all certifi `
    --workpath $BuildWorkDir `
    --specpath $BuildWorkDir `
    --distpath $DistDir `
    $GuiScript

if ($LASTEXITCODE -eq 0) {
    Write-Host "Hoan tat! File app nam tai: $(Join-Path $DistDir 'MS Rewards Farmer.exe')"
}
exit $LASTEXITCODE
