# Per-user local install script for Redseal (copies dist\Redseal and creates Desktop & Start Menu shortcuts)
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SourceDir = Join-Path $Root "dist\Redseal"
$SourceExe = Join-Path $SourceDir "Redseal.exe"
if (-not (Test-Path $SourceExe)) {
    throw "Built app not found at $SourceExe. Run .\packaging\build.ps1 first."
}

$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\Redseal"
$InstalledExe = Join-Path $InstallDir "Redseal.exe"

Write-Host "Installing Redseal to $InstallDir..."
if (Test-Path $InstallDir) {
    Remove-Item -Path $InstallDir -Recurse -Force
}
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Copy-Item -Path (Join-Path $SourceDir "*") -Destination $InstallDir -Recurse -Force

$Shell = New-Object -ComObject WScript.Shell
$DesktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "Redseal.lnk"
$StartMenuDir = [Environment]::GetFolderPath("Programs")
$StartMenuLink = Join-Path $StartMenuDir "Redseal.lnk"

foreach ($LinkPath in @($DesktopLink, $StartMenuLink)) {
    $Shortcut = $Shell.CreateShortcut($LinkPath)
    $Shortcut.TargetPath = $InstalledExe
    $Shortcut.WorkingDirectory = $InstallDir
    $Shortcut.IconLocation = "$InstalledExe,0"
    $Shortcut.Description = "Redseal Offline Password Vault"
    $Shortcut.Save()
    Write-Host "Created shortcut: $LinkPath"
}

Write-Host "Redseal installed! Your vault data lives safely in: $env:LOCALAPPDATA\Redseal\redseal.pvlt"
