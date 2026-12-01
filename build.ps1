param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать окружение Python' }
}
$buildPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $buildPython -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить зависимости' }
if (-not (Test-Path -LiteralPath 'vendor\zapret\bin\winws.exe')) {
    & $buildPython tools/prepare_vendor.py --download
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить компоненты' }
}
& $buildPython -m PyInstaller --noconfirm --clean KORSHUNZapret.spec
if ($LASTEXITCODE -ne 0) { throw 'Сборка не удалась' }
Write-Output 'Готово: dist\KORSHUN ZAPRET\KORSHUN ZAPRET.exe'
