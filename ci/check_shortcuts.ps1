# Exercise the existing shortcut path on the disposable Windows build runner.
param(
    [Parameter(Mandatory)][string] $AppDir,
    [Parameter(Mandatory)][ValidateSet('Seed','Verify','Removed')][string] $Stage
)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_OS -ne 'Windows' -or $env:DTS_CI_SHORTCUTS -ne 'github-hosted') {
    throw 'Shortcut regression requires a hosted build runner'
}
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'DidisTuningSuite.lnk'
$start = Join-Path ([Environment]::GetFolderPath('Programs')) 'DidisTuningSuite'
$main = Join-Path $start 'DidisTuningSuite.lnk'
$bench = Join-Path $start 'RNA RB7 RAM Bench Probe (Read Only).lnk'
$exe = Join-Path $AppDir 'AlonePerfs_Realtime_Tuner.exe'
$icon = Join-Path $AppDir '_internal\assets\branding\DidisTuningSuite.ico'
$shell = New-Object -ComObject WScript.Shell

function Test-PortraitLink([string] $Path, [string] $Arguments) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing shortcut $Path" }
    $link = $shell.CreateShortcut($Path)
    if ($link.TargetPath -ne $exe -or $link.Arguments -ne $Arguments) { throw "Wrong target or arguments on $Path" }
    $parts = $link.IconLocation -split ',\s*(?=\d+$)'
    if ($parts.Count -ne 2 -or $parts[0].Trim('"') -ne $icon -or $parts[1] -ne '0') {
        throw "Wrong icon on $Path ($($link.IconLocation))"
    }
    Write-Output "PORTRAIT_SHORTCUT_OK $Path"
}
if ($Stage -eq 'Removed') {
    foreach ($path in @($desktop, $main, $bench, $icon)) {
        if (Test-Path -LiteralPath $path) { throw "Uninstaller left $path" }
    }
    Write-Output 'PASS shortcut cleanup'
    return
}
if ((Get-FileHash -LiteralPath $icon).Hash -ne (Get-FileHash 'assets/branding/DidisTuningSuite.ico').Hash) {
    throw 'Wrong installed portrait'
}
Test-PortraitLink $main ''
Test-PortraitLink $bench '--bench-probe'
if ($Stage -eq 'Seed') {
    if (Test-Path -LiteralPath $desktop) { throw 'Fresh silent installation unexpectedly created a Desktop link' }
    $link = $shell.CreateShortcut($desktop)
    $link.TargetPath = $exe
    $link.WorkingDirectory = $AppDir
    $link.IconLocation = "$env:SystemRoot\System32\shell32.dll, 3"
    $link.Save()
    Write-Output 'Seeded Desktop link with an old icon'
} else {
    Test-PortraitLink $desktop ''
    Write-Output 'PASS silent update replaced stale icon and kept shortcut targets'
}
