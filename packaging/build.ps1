# Builds Redseal standalone Windows app, portable ZIP, optional Inno Setup installer, and SHA256SUMS.txt
param(
    [string]$Version = "1.0.0"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $Root "env\Scripts\python.exe"
$PyInstaller = Join-Path $Root "env\Scripts\pyinstaller.exe"
$DistDir = Join-Path $Root "dist\Redseal"
$ExePath = Join-Path $DistDir "Redseal.exe"
$ReleaseDir = Join-Path $Root "release"

if (-not (Test-Path $Python)) {
    throw "Virtual environment Python not found at $Python"
}
if (-not (Test-Path $PyInstaller)) {
    throw "PyInstaller not installed in env. Run: .\env\Scripts\pip.exe install -r packaging\requirements-build.txt"
}

Write-Host "[1/5] Generating multi-size redseal.ico..."
& $Python (Join-Path $PSScriptRoot "generate_icon.py")
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed." }

Write-Host "[2/5] Building dist\Redseal\Redseal.exe with PyInstaller..."
Push-Location $Root
try {
    & $PyInstaller --clean --noconfirm (Join-Path $PSScriptRoot "redseal.spec")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }
} finally {
    Pop-Location
}

Write-Host "[3/5] Running packaged binary self-check (--check)..."
$env:QT_QPA_PLATFORM = "offscreen"
try {
    $CheckProc = Start-Process -FilePath $ExePath -ArgumentList "--check" -Wait -PassThru
    if ($CheckProc.ExitCode -ne 0) { throw "Packaged Redseal.exe --check failed with exit code $($CheckProc.ExitCode)." }
} finally {
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
}

# Verify Qt6Network.dll was not bundled
$NetDlls = Get-ChildItem -Path $DistDir -Recurse -Filter "*Qt6Network*.dll" -ErrorAction SilentlyContinue
if ($NetDlls) {
    throw "Unexpected networking DLL found in bundle: $($NetDlls.FullName -join ', ')"
}

Write-Host "[4/5] Packaging portable ZIP and checking for Inno Setup..."
New-Item -ItemType Directory -Path $ReleaseDir -Force | Out-Null
$ZipPath = Join-Path $ReleaseDir "Redseal-$Version-Windows-Portable.zip"
if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
Compress-Archive -Path (Join-Path $DistDir "*") -DestinationPath $ZipPath -CompressionLevel Optimal

$Iscc = $null
$IsccCmd = Get-Command iscc -ErrorAction SilentlyContinue
if ($IsccCmd) {
    $Iscc = $IsccCmd.Source
} else {
    foreach ($candidate in @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )) {
        if (Test-Path $candidate) {
            $Iscc = $candidate
            break
        }
    }
}

if ($Iscc) {
    Write-Host "      Found Inno Setup at $Iscc — compiling Setup installer..."
    & $Iscc (Join-Path $PSScriptRoot "redseal.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
} else {
    Write-Host "      Inno Setup not installed; skipping Redseal-$Version-Setup.exe."
    Write-Host "      To build the Setup installer, run: winget install JRSoftware.InnoSetup"
}

Write-Host "[5/5] Writing release\SHA256SUMS.txt..."
$Artifacts = Get-ChildItem -Path $ReleaseDir -File | Where-Object { $_.Name -ne "SHA256SUMS.txt" } | Sort-Object Name
$Lines = foreach ($f in $Artifacts) {
    $Hash = (Get-FileHash -Path $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$Hash  $($f.Name)"
}
Set-Content -Path (Join-Path $ReleaseDir "SHA256SUMS.txt") -Value $Lines -Encoding ASCII

Write-Host "Done! Release artifacts in: $ReleaseDir"
$Lines | ForEach-Object { Write-Host "  $_" }
