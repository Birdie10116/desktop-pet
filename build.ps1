<#
Build the one-folder DesktopPet application and (optionally) the Inno Setup
installer.

Usage (from any directory):
    powershell -ExecutionPolicy Bypass -File .\build.ps1
    powershell -ExecutionPolicy Bypass -File .\build.ps1 -SkipInstaller
#>

param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "找不到 .venv\Scripts\python.exe；请先按 requirements.txt 创建并安装虚拟环境。"
}

$isccCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $SkipInstaller -and -not $iscc) {
    throw "找不到 Inno Setup 6 的 ISCC.exe；请安装 Inno Setup 6，或使用 -SkipInstaller 只生成 exe。"
}

# PyInstaller 的 Qt hook 通过 QLibraryInfo 获取插件目录，遇到非 ASCII 用户名时
# 会变成 “?”，导致构建失败。通过一个 ASCII 路径的目录联接（junction）运行构建
# 即可绕过；产物仍写回真实项目目录。
$buildRoot = $root
$junction = $null
if ($root -match "[^\x00-\x7F]") {
    $junction = Join-Path $env:PUBLIC ("DesktopPetBuild-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    New-Item -ItemType Junction -Path $junction -Target $root | Out-Null
    $buildRoot = $junction
}

$preloadDir = $null
$previousPythonPath = $env:PYTHONPATH
try {
    # PyInstaller imports Qt bindings before other packages while probing binary
    # dependencies. Importing onnxruntime after PyQt5 can crash on Windows, so
    # preload it in every Python process started for the build.
    $preloadDir = Join-Path $env:TEMP ("DesktopPetBuildPreload-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    New-Item -ItemType Directory -Path $preloadDir | Out-Null
    Set-Content -LiteralPath (Join-Path $preloadDir "sitecustomize.py") -Value "import onnxruntime`n" -Encoding ascii
    $env:PYTHONPATH = if ($previousPythonPath) { "$preloadDir;$previousPythonPath" } else { $preloadDir }

    $buildPython = Join-Path $buildRoot ".venv\Scripts\python.exe"
    $log = Join-Path $buildRoot "pyinstaller-build.log"
    $distDir = Join-Path $root "dist"
    $appDir = Join-Path $distDir "DesktopPet"
    if (Test-Path -LiteralPath $appDir) {
        Remove-Item -LiteralPath $appDir -Recurse -Force
    }
    # Remove the obsolete one-file build so the delivery directory only
    # contains the new one-folder application and its installer.
    $legacyExe = Join-Path $distDir "DesktopPet.exe"
    if (Test-Path -LiteralPath $legacyExe) {
        Remove-Item -LiteralPath $legacyExe -Force
    }
    Push-Location -LiteralPath $buildRoot
    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $buildPython -m PyInstaller --noconfirm --clean --onedir --windowed `
            --name DesktopPet --icon assets\app.ico `
            --add-data "assets;assets" `
            --add-data "config.json;." `
            --add-data "quotes.json;." `
            --add-data "prank_config.json;." `
            --runtime-hook "packaging\rthook_preload_onnxruntime.py" `
            --copy-metadata pymatting `
            --copy-metadata rembg `
            --log-level INFO main.py *> $log
        $pyInstallerExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorAction
        Pop-Location
    }
    if ($pyInstallerExit -ne 0) {
        if (Test-Path -LiteralPath $log) {
            Get-Content -LiteralPath $log -Tail 80 | Out-String | Write-Host
        }
        throw "PyInstaller 构建失败，退出码 $pyInstallerExit"
    }
} finally {
    $env:PYTHONPATH = $previousPythonPath
    if ($preloadDir -and (Test-Path -LiteralPath $preloadDir)) {
        Remove-Item -LiteralPath $preloadDir -Recurse -Force
    }
    if ($junction -and (Test-Path -LiteralPath $junction)) {
        # rmdir removes only the junction; it must not delete the real project.
        & cmd /c rmdir "$junction" | Out-Null
    }
}

$appDir = Join-Path $root "dist\DesktopPet"
$exe = Join-Path $appDir "DesktopPet.exe"
if (-not (Test-Path -LiteralPath $exe)) {
    throw "PyInstaller 未生成 dist\DesktopPet\DesktopPet.exe"
}
if (-not (Test-Path -LiteralPath (Join-Path $root "README.md"))) {
    throw "找不到 README.md"
}
Copy-Item -LiteralPath (Join-Path $root "README.md") -Destination (Join-Path $appDir "README.md") -Force
$appAssetsDir = Join-Path $appDir "assets"
New-Item -ItemType Directory -Path $appAssetsDir -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $root "assets\app.ico") -Destination (Join-Path $appAssetsDir "app.ico") -Force
Write-Host "已生成 $exe (onedir)"

if (-not $SkipInstaller) {
    $iss = Join-Path $root "installer\DesktopPetSetup.iss"
    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $iscc $iss
        $isccExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorAction
    }
    if ($isccExit -ne 0) {
        throw "Inno Setup 编译失败，退出码 $isccExit"
    }
    $setup = Join-Path $root "dist\DesktopPetSetup.exe"
    if (-not (Test-Path -LiteralPath $setup)) {
        throw "Inno Setup 未生成 dist\DesktopPetSetup.exe"
    }
    Write-Host "已生成 $setup"
}
