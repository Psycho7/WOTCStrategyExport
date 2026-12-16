<#
  Extract the latest (or all) WOTCStrategyExport blocks from Launch.log and decode them.
  Usage:
    pwsh -File Read-XseExport.ps1                 # latest complete export, decoded, to stdout
    pwsh -File Read-XseExport.ps1 -All            # every export in the log
    pwsh -File Read-XseExport.ps1 -LogPath <file> # read another log (e.g. a Launch-backup-*.log)
  If the log read is a Launch.log with no complete export (e.g. the game was restarted), the
  newest Launch-backup-*.log next to it that has one is read instead, after a "# ..." line naming it.
    pwsh -File Read-XseExport.ps1 -Raw            # do not decode \uXXXX escapes
#>
param(
    # The game writes under the user's Documents folder, wherever it is redirected (OneDrive).
    [string] $LogPath = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'my games\XCOM2 War of the Chosen\XComGame\Logs\Launch.log'),
    [switch] $All,
    [switch] $Raw
)

function Decode-Xse([string] $s) {
    $sb = [System.Text.StringBuilder]::new()
    $i = 0
    while ($i -lt $s.Length) {
        $c = $s[$i]
        if ($c -eq '\' -and $i + 1 -lt $s.Length) {
            $n = $s[$i + 1]
            if ($n -eq 'u' -and $i + 5 -lt $s.Length) {
                [void]$sb.Append([char][Convert]::ToInt32($s.Substring($i + 2, 4), 16)); $i += 6; continue
            }
            if ($n -eq 'n') { [void]$sb.Append("`n"); $i += 2; continue }
            if ($n -eq '\') { [void]$sb.Append('\'); $i += 2; continue }
        }
        [void]$sb.Append($c); $i++
    }
    $sb.ToString()
}

# Complete BEGIN..END blocks in one log file; an empty array if the file is missing.
function Get-XseBlocks([string] $Path) {
    $blocks = @()
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return ,$blocks }
    # The game keeps Launch.log open; read it with shared access.
    $fs = [System.IO.File]::Open($Path, 'Open', 'Read', 'ReadWrite')
    $reader = [System.IO.StreamReader]::new($fs, [System.Text.Encoding]::Default, $true)
    $text = $reader.ReadToEnd(); $reader.Close()

    $cur = $null
    foreach ($line in $text -split "`r?`n") {
        $idx = $line.IndexOf('XSE|')
        if ($idx -lt 0) { continue }
        $body = $line.Substring($idx + 4)
        if ($body.StartsWith('BEGIN|')) { $cur = [System.Collections.Generic.List[string]]::new() }
        if ($null -ne $cur) { $cur.Add($body) }
        if ($body.StartsWith('END|') -and $null -ne $cur) { $blocks += ,$cur; $cur = $null }
    }
    return ,$blocks
}

$blocks = Get-XseBlocks $LogPath

# On startup the game renames the previous Launch.log to Launch-backup-<time>.log, so after a
# restart the last export is in a backup. When reading a Launch.log, fall back to the newest
# backup next to it that has one, and say so: it comes from an earlier game process.
if ($blocks.Count -eq 0 -and (Split-Path -Leaf $LogPath) -eq 'Launch.log') {
    $logDir = Split-Path -Parent $LogPath
    $backups = @(Get-ChildItem -LiteralPath $logDir -Filter 'Launch-backup-*.log' -File -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending)
    foreach ($b in $backups) {
        $blocks = Get-XseBlocks $b.FullName
        if ($blocks.Count -gt 0) {
            Write-Output ("# Launch.log has no complete export. Reading an earlier game process's log: {0} (last written {1:yyyy-MM-dd HH:mm})" -f $b.Name, $b.LastWriteTime)
            Write-Output ''
            break
        }
    }
}

if ($blocks.Count -eq 0) {
    $where = if ((Split-Path -Leaf $LogPath) -eq 'Launch.log') { "$LogPath or the Launch-backup-*.log files next to it" } else { $LogPath }
    Write-Output "No complete XSE export found in $where"; exit 1
}
$first = if ($All) { 0 } else { $blocks.Count - 1 }
for ($k = $first; $k -lt $blocks.Count; $k++) {
    foreach ($l in $blocks[$k]) { if ($Raw) { $l } else { Decode-Xse $l } }
    ''
}
