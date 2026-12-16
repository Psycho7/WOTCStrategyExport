<#
  Extract the latest (or all) WOTCStrategyExport blocks from Launch.log and decode them.
  Usage:
    pwsh -File Read-XseExport.ps1                 # latest complete export, decoded, to stdout
    pwsh -File Read-XseExport.ps1 -All            # every export in the log
    pwsh -File Read-XseExport.ps1 -LogPath <file> # read another log (e.g. a Launch-backup-*.log)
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

# The game keeps Launch.log open; read it with shared access.
$fs = [System.IO.File]::Open($LogPath, 'Open', 'Read', 'ReadWrite')
$reader = [System.IO.StreamReader]::new($fs, [System.Text.Encoding]::Default, $true)
$text = $reader.ReadToEnd(); $reader.Close()

$blocks = @(); $cur = $null
foreach ($line in $text -split "`r?`n") {
    $idx = $line.IndexOf('XSE|')
    if ($idx -lt 0) { continue }
    $body = $line.Substring($idx + 4)
    if ($body.StartsWith('BEGIN|')) { $cur = [System.Collections.Generic.List[string]]::new() }
    if ($null -ne $cur) { $cur.Add($body) }
    if ($body.StartsWith('END|') -and $null -ne $cur) { $blocks += ,$cur; $cur = $null }
}

if ($blocks.Count -eq 0) { Write-Output "No complete XSE export found in $LogPath"; exit 1 }
$first = if ($All) { 0 } else { $blocks.Count - 1 }
for ($k = $first; $k -lt $blocks.Count; $k++) {
    foreach ($l in $blocks[$k]) { if ($Raw) { $l } else { Decode-Xse $l } }
    ''
}
