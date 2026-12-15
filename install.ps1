# Installs the built app for the current user (no admin needed):
#   copies dist\AI Social Video Editor  ->  %LOCALAPPDATA%\Programs\AI Social Video Editor
#   adds Start menu and Desktop shortcuts
# Run build_exe.bat first. To uninstall: delete that folder and the two shortcuts.

$ErrorActionPreference = "Stop"
$name = "AI Social Video Editor"
$src  = Join-Path $PSScriptRoot "dist\$name"
$dest = Join-Path $env:LOCALAPPDATA "Programs\$name"
if (-not (Test-Path "$src\$name.exe")) { throw "Build first: run build_exe.bat" }

# never close the app for you: it may be in the middle of making videos
$busy = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "$dest\*" }
if ($busy) { throw "$name is running (maybe making videos). Close it when it is finished, then run install again." }
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
Copy-Item $src $dest -Recurse

$shell = New-Object -ComObject WScript.Shell
$links = @(
  (Join-Path ([Environment]::GetFolderPath("Programs")) "$name.lnk"),
  (Join-Path ([Environment]::GetFolderPath("Desktop"))  "$name.lnk")
)
foreach ($l in $links) {
  $s = $shell.CreateShortcut($l)
  $s.TargetPath = "$dest\$name.exe"
  $s.WorkingDirectory = $dest
  $s.IconLocation = "$dest\$name.exe,0"
  $s.Description = "Edit videos for every social platform and post them after your approval"
  $s.Save()
}
Write-Host "Installed to $dest"
Write-Host "Shortcuts: Start menu and Desktop"
