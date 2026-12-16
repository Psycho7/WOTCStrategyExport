<#
  Archive every WOTCStrategyExport block from the game logs, one decoded file per export.
  Runs outside the game. Each poll opens a log, reads it and closes it again, so the game
  can still rotate Launch.log when it starts.
  Usage:
    pwsh -File Watch-XseExport.ps1                                # poll until Ctrl+C
    pwsh -File Watch-XseExport.ps1 -Once                          # one pass, then exit
    pwsh -File Watch-XseExport.ps1 -LogDir <dir> -ArchiveDir <dir>
  Layout under ArchiveDir:
    legacy/<date>_h<history>_<hash>.txt   exports without a campaign field (format v1 to v6)
    latest.txt                            copy of the most recent export
    timeline.jsonl                        one JSON line per export, duplicates included
    .watch/seen.txt                       blocks already handled, so a rerun adds nothing
#>
param(
    [string] $LogDir = (Join-Path $HOME 'Documents' 'my games' 'XCOM2 War of the Chosen' 'XComGame' 'Logs'),
    [string] $ArchiveDir = (Join-Path $HOME 'XseArchive'),
    [switch] $Once
)

$ErrorActionPreference = 'Stop'

$PollSeconds = 2
$LiveLogName = 'Launch.log'
$BackupLogFilter = 'Launch-backup-*.log'
$LegacyDirName = 'legacy'
$LatestName = 'latest.txt'
# Content hash characters kept in file names; also the key used to find duplicates.
$HashLength = 12
# Launch.log starts with "Log: Log file open, <date time>"; a different head means a new file.
$HeadBytes = 64
# One byte per char: string offsets stay byte offsets, and hashes see the raw bytes.
$Latin1 = [System.Text.Encoding]::GetEncoding(28591)
$Utf8 = [System.Text.UTF8Encoding]::new($false)

$TimelinePath = Join-Path $ArchiveDir 'timeline.jsonl'
$SeenDir = Join-Path $ArchiveDir '.watch'
$SeenPath = Join-Path $SeenDir 'seen.txt'

function Decode-Xse([string] $s) {
    [regex]::Replace($s, '\\(?:u([0-9A-Fa-f]{4})|n|\\)', [System.Text.RegularExpressions.MatchEvaluator] {
            param($m)
            if ($m.Groups[1].Success) { return [string][char][Convert]::ToInt32($m.Groups[1].Value, 16) }
            if ($m.Value -eq '\n') { return "`n" }
            return '\'
        })
}

function Get-Sha1Hex([string] $text) {
    [Convert]::ToHexString([System.Security.Cryptography.SHA1]::HashData($Latin1.GetBytes($text))).ToLowerInvariant()
}

function ConvertFrom-XseRecord([string] $body) {
    $fields = @{}
    foreach ($part in $body.Split([char]'|') | Select-Object -Skip 1) {
        $eq = $part.IndexOf('=')
        if ($eq -gt 0) { $fields[$part.Substring(0, $eq)] = $part.Substring($eq + 1) }
    }
    $fields
}

function Open-Log([string] $path) {
    # Share ReadWrite and Delete: the game keeps writing Launch.log and renames it on its next start.
    [System.IO.File]::Open($path, 'Open', 'Read', [System.IO.FileShare]'ReadWrite, Delete')
}

function Read-ToEnd([System.IO.Stream] $stream) {
    [System.IO.StreamReader]::new($stream, $Latin1, $false).ReadToEnd()
}

function Write-FileAtomic([string] $path, [string] $text) {
    $tmp = "$path.tmp"
    [System.IO.File]::WriteAllText($tmp, $text, $Utf8)
    [System.IO.File]::Move($tmp, $path, $true)
}

# Splits log text into complete BEGIN..END blocks. $Consumed gets how many chars are done with:
# up to the BEGIN of a block still being written, else up to the last complete line.
# With $IsFinal (a backup log that no longer grows) the last line counts as complete.
function Get-XseBlocks([string] $Text, [bool] $IsFinal, [string] $Source, [ref] $Consumed) {
    $blocks = [System.Collections.Generic.List[object]]::new()
    $lines = $Text.Split([char]"`n")
    $count = if ($IsFinal) { $lines.Length } else { $lines.Length - 1 }
    $pos = 0
    $cur = $null
    $curStart = 0

    for ($i = 0; $i -lt $count; $i++) {
        $lineStart = $pos
        $pos += $lines[$i].Length + 1
        $raw = $lines[$i].TrimEnd([char]"`r")
        $idx = $raw.IndexOf('XSE|')
        if ($idx -lt 0) { continue }

        $body = $raw.Substring($idx + 4)
        if ($body.StartsWith('BEGIN|')) {
            if ($null -ne $cur) { Write-Warning "${Source}: export without END dropped: $($cur.Bodies[0])" }
            $cur = @{ Raw = [System.Collections.Generic.List[string]]::new(); Bodies = [System.Collections.Generic.List[string]]::new() }
            $curStart = $lineStart
        }
        if ($null -eq $cur) { continue }

        $cur.Raw.Add($raw)
        $cur.Bodies.Add($body)
        if ($body.StartsWith('END|')) {
            $blocks.Add($cur)
            $cur = $null
        }
    }

    if ($null -ne $cur -and $IsFinal) { Write-Warning "${Source}: export without END dropped: $($cur.Bodies[0])" }
    $Consumed.Value = if ($null -ne $cur -and -not $IsFinal) { $curStart } else { [Math]::Min($pos, $Text.Length) }
    , $blocks
}

function Save-Block($Block) {
    # The whole raw block, timestamps included, identifies one export; it is the same in
    # Launch.log and in the backup the game renames it to.
    $key = Get-Sha1Hex ($Block.Raw -join "`n")
    if ($Seen.Contains($key)) { return }

    $bodies = $Block.Bodies
    $begin = ConvertFrom-XseRecord $bodies[0]
    # Format v7 adds campaign, load and PHASE, which this script does not read yet. Leave such
    # blocks unseen so that a later version archives them.
    if ($begin.ContainsKey('campaign')) {
        Write-Warning "Format v$($begin['v']) export $($begin['export']) skipped: campaign exports are not supported yet"
        return
    }

    $hash = (Get-Sha1Hex ($bodies.GetRange(1, $bodies.Count - 2) -join "`n")).Substring(0, $HashLength)
    $decoded = [System.Text.StringBuilder]::new()
    foreach ($body in $bodies) { [void]$decoded.Append((Decode-Xse $body)).Append("`n") }
    $text = $decoded.ToString()

    $record = [ordered]@{
        campaign = $null; load = $null; load_kind = $null; seq = $null
        date = $begin['date']; history = [long]$begin['history']; trigger = $begin['trigger']
        screen = $null; rewind = $null; campaign_changed = $null
        file = $null; dup_of = $null
    }
    if ($ByHash.ContainsKey($hash)) {
        $record.dup_of = $ByHash[$hash]
    }
    else {
        $name = '{0}_h{1}_{2}.txt' -f ($begin['date'] -replace ':', '-'), $begin['history'], $hash
        $dir = Join-Path $ArchiveDir $LegacyDirName
        New-Item -ItemType Directory -Force $dir | Out-Null
        Write-FileAtomic (Join-Path $dir $name) $text
        $record.file = "$LegacyDirName/$name"
        $ByHash[$hash] = $record.file
    }

    [System.IO.File]::AppendAllText($TimelinePath, ($record | ConvertTo-Json -Compress) + "`n", $Utf8)
    [System.IO.File]::AppendAllText($SeenPath, "$key`n", $Utf8)
    [void]$Seen.Add($key)
    if ($record.file) { Write-Host "saved  $($record.file)" } else { Write-Host "dup of $($record.dup_of)" }

    # A reader holding latest.txt open can make the replace fail; the next export rewrites it.
    try { Write-FileAtomic (Join-Path $ArchiveDir $LatestName) $text }
    catch { Write-Warning "latest.txt not updated: $_" }
}

function Read-BackupLogs {
    foreach ($file in Get-ChildItem -LiteralPath $LogDir -Filter $BackupLogFilter -File | Sort-Object Name) {
        $id = '{0}|{1}|{2}' -f $file.Name, $file.Length, $file.LastWriteTimeUtc.Ticks
        if ($BackupsDone.Contains($id)) { continue }

        $fs = Open-Log $file.FullName
        try { $text = Read-ToEnd $fs } finally { $fs.Dispose() }
        $consumed = 0
        $blocks = Get-XseBlocks $text $true $file.Name ([ref]$consumed)
        foreach ($block in $blocks) { Save-Block $block }
        [void]$BackupsDone.Add($id)
    }
}

function Read-LiveLog {
    $path = Join-Path $LogDir $LiveLogName
    if (-not (Test-Path -LiteralPath $path)) { return }

    $fs = Open-Log $path
    try {
        $buf = [byte[]]::new($HeadBytes)
        if ($fs.Read($buf, 0, $HeadBytes) -lt $HeadBytes) { return }
        $head = $Latin1.GetString($buf)
        # Rotated: start the new file from the top. The old file's unread tail is now a backup.
        if ($head -ne $script:LiveHead -or $fs.Length -lt $script:LiveOffset) {
            $script:LiveHead = $head
            $script:LiveOffset = 0
        }
        [void]$fs.Seek($script:LiveOffset, 'Begin')
        $text = Read-ToEnd $fs
    }
    finally { $fs.Dispose() }

    $consumed = 0
    $blocks = Get-XseBlocks $text $false $LiveLogName ([ref]$consumed)
    foreach ($block in $blocks) { Save-Block $block }
    $script:LiveOffset += $consumed
}

if (-not (Test-Path -LiteralPath $LogDir -PathType Container)) {
    throw "Log folder not found: $LogDir (pass -LogDir)"
}
New-Item -ItemType Directory -Force $SeenDir | Out-Null

$Seen = [System.Collections.Generic.HashSet[string]]::new()
if (Test-Path -LiteralPath $SeenPath) {
    foreach ($line in [System.IO.File]::ReadAllLines($SeenPath)) { if ($line) { [void]$Seen.Add($line) } }
}

# Content hash -> archived file (relative path), rebuilt from the file names on every start.
$ByHash = @{}
foreach ($file in Get-ChildItem -LiteralPath $ArchiveDir -Recurse -File -Filter '*.txt') {
    if ($file.Name -match "_([0-9a-f]{$HashLength})\.txt$") {
        $ByHash[$Matches[1]] = [System.IO.Path]::GetRelativePath($ArchiveDir, $file.FullName).Replace('\', '/')
    }
}

$BackupsDone = [System.Collections.Generic.HashSet[string]]::new()
$LiveHead = ''
$LiveOffset = 0L

while ($true) {
    # Backups first: on rotation the newest backup holds exports older than the new Launch.log.
    try {
        Read-BackupLogs
        Read-LiveLog
    }
    catch {
        if ($Once) { throw }
        Write-Warning "Poll failed, retrying: $_"
    }
    if ($Once) { break }
    Start-Sleep -Seconds $PollSeconds
}
