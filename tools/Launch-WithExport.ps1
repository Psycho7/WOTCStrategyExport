<#
  The CN launcher only lists Steam Workshop mods. On every launch it rewrites:
    - <game>\XComGame\Config\DefaultModOptions.ini   (active mod list)
    - Documents\...\Config\XComEngine.ini             (ModRootDirs = workshop folder only,
                                                        so the local XComGame\Mods is never scanned)
  This script (backing up each file before changing it, to D:\XCOM2Mods\_backup\launch\<timestamp>\):
    1. appends ActiveMods="WOTCStrategyExport" to DefaultModOptions.ini if missing
    2. adds the local XComGame\Mods folder to ModRootDirs in the user XComEngine.ini if missing
    3. starts XCom2.exe directly with -review -noRedscreens -allowconsole
  Use -NoLaunch to only do steps 1-2. Refuses to run while the game is running.
#>
param([switch] $NoLaunch)

$ModName  = 'WOTCStrategyExport'
$GameRoot = 'D:\SteamLibrary\steamapps\common\XCOM 2\XCom2-WarOfTheChosen'
$ModOptionsIni = Join-Path $GameRoot 'XComGame\Config\DefaultModOptions.ini'
# The game keeps its user config under the Documents folder, wherever it is redirected (OneDrive).
$UserEngineIni = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'my games\XCOM2 War of the Chosen\XComGame\Config\XComEngine.ini'
$LocalModsDir  = Join-Path $GameRoot 'XComGame\Mods\'
$Exe      = Join-Path $GameRoot 'Binaries\Win64\XCom2.exe'
$BackupDir = Join-Path 'D:\XCOM2Mods\_backup\launch' (Get-Date -Format 'yyyyMMdd-HHmmss')
$enc  = [System.Text.Encoding]::GetEncoding(28591)   # byte-preserving read/write

if (Get-Process -Name 'XCom2' -ErrorAction SilentlyContinue) {
    throw "XCOM 2 is running. Quit the game first (it may write its config back on exit)."
}
if (-not (Get-Process -Name 'steam' -ErrorAction SilentlyContinue)) {
    throw "Steam is not running. Start Steam first (without it Steamworks is unavailable; a launch like that crashed on 2026-12-15)."
}
if (-not (Test-Path (Join-Path $GameRoot "XComGame\Mods\$ModName\$ModName.XComMod"))) {
    throw "Mod is not deployed to $GameRoot\XComGame\Mods\$ModName - run build.cmd first."
}

function Backup-File([string] $path) {
    New-Item -ItemType Directory -Force $BackupDir | Out-Null
    Copy-Item $path $BackupDir
    Write-Host "Backed up $path -> $BackupDir"
}

# 1. Active mod list
$text = [System.IO.File]::ReadAllText($ModOptionsIni, $enc)
$pattern = '(?m)^\s*ActiveMods\s*=\s*"?' + [regex]::Escape($ModName) + '"?\s*$'
if ($text -match $pattern) {
    Write-Host "ActiveMods already contains $ModName"
} else {
    Backup-File $ModOptionsIni
    if (-not $text.EndsWith("`r`n")) { $text += "`r`n" }
    $text += "ActiveMods=`"$ModName`"`r`n"
    [System.IO.File]::WriteAllText($ModOptionsIni, $text, $enc)
    Write-Host "Added ActiveMods=`"$ModName`" to $ModOptionsIni"
}

# 2. Mod root dirs (user XComEngine.ini)
$lines = [System.Collections.Generic.List[string]]::new()
$lines.AddRange([string[]](([System.IO.File]::ReadAllText($UserEngineIni, $enc)) -split "`r`n"))
$hdr = $lines.FindIndex([Predicate[string]]{ param($l) $l.Trim() -ieq '[Engine.DownloadableContentEnumerator]' })
if ($hdr -lt 0) {
    Write-Host "No [Engine.DownloadableContentEnumerator] section in user XComEngine.ini; game defaults (incl. local Mods) apply."
} else {
    $end = $hdr + 1
    while ($end -lt $lines.Count -and -not $lines[$end].TrimStart().StartsWith('[')) { $end++ }
    $hasLocal = $false; $lastRoot = $hdr
    for ($i = $hdr + 1; $i -lt $end; $i++) {
        if ($lines[$i] -match '^\s*[+]?ModRootDirs\s*=') {
            $lastRoot = $i
            if ($lines[$i] -match '(?i)XComGame[\\/]Mods') { $hasLocal = $true }
        }
    }
    if ($hasLocal) {
        Write-Host "ModRootDirs already includes the local Mods folder"
    } else {
        Backup-File $UserEngineIni
        $lines.Insert($lastRoot + 1, "ModRootDirs=$LocalModsDir")
        [System.IO.File]::WriteAllText($UserEngineIni, ($lines -join "`r`n"), $enc)
        Write-Host "Added ModRootDirs=$LocalModsDir to $UserEngineIni"
    }
}

if (-not $NoLaunch) {
    Write-Host "Starting $Exe"
    Start-Process -FilePath $Exe -ArgumentList '-review','-noRedscreens','-allowconsole' -WorkingDirectory (Split-Path $Exe)
}
