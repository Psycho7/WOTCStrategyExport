<#
  Archive every WOTCStrategyExport block from the game logs, one decoded file per export.
  Runs outside the game. Each poll opens a log, reads it and closes it again, so the game
  can still rotate Launch.log when it starts.
  Usage:
    pwsh -File Watch-XseExport.ps1                                # poll until Ctrl+C
    pwsh -File Watch-XseExport.ps1 -Once                          # one pass, then exit
    pwsh -File Watch-XseExport.ps1 -LogDir <dir> -ArchiveDir <dir>
  Layout under ArchiveDir:
    <campaign>-<sha1>/<date>_h<history>_l<load>_<hash>.txt   exports with a CAMPAIGN line (v7)
    <campaign>-<sha1>/latest.txt          copy of the campaign's most recent export
    unknown-campaign/                     v7+ exports whose CAMPAIGN line has an empty campaign
    legacy/<date>_h<history>_<hash>.txt   exports without a CAMPAIGN line (format v1 to v6)
    latest.txt                            copy of the most recent export
    phase.txt                             "phase=<p>" from the newest PHASE line, or
                                          "phase=strategy" once an export follows it;
                                          then the newest PHASE line itself
    timeline.jsonl                        one JSON line per export, duplicates included
    .watch/seen.txt                       blocks and PHASE lines already handled, so a rerun adds nothing
#>
param(
    # The game writes under the user's Documents folder, wherever it is redirected (OneDrive).
    [string] $LogDir = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'my games' 'XCOM2 War of the Chosen' 'XComGame' 'Logs'),
    [string] $ArchiveDir = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'XseArchive'),
    [switch] $Once
)

$ErrorActionPreference = 'Stop'

# .NET file calls resolve relative paths against the process folder, cmdlets against the
# PowerShell location; make both see the same folders.
$LogDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($LogDir)
$ArchiveDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ArchiveDir)

$PollSeconds = 2
$LiveLogName = 'Launch.log'
$BackupLogFilter = 'Launch-backup-*.log'
$LegacyDirName = 'legacy'
$UnknownCampaignDirName = 'unknown-campaign'
$LatestName = 'latest.txt'
$PhaseName = 'phase.txt'
# Exports only happen on the strategy layer, so an export after a PHASE line means it is over.
$StrategyPhase = 'strategy'
# Content hash characters kept in file names; also the key used to find duplicates.
$HashLength = 12
# Campaign start time hash characters appended to the campaign folder name.
$CampaignHashLength = 8
# Not allowed in Windows file names, plus whitespace.
$UnsafeNameChars = '[<>:"/\\|?*\x00-\x1F\s]'
# Launch.log starts with "Log: Log file open, <date time>"; a different head means a new file.
$HeadBytes = 64
# One byte per char: string offsets stay byte offsets, and hashes see the raw bytes.
$Latin1 = [System.Text.Encoding]::GetEncoding(28591)
$Utf8 = [System.Text.UTF8Encoding]::new($false)

$TimelinePath = Join-Path $ArchiveDir 'timeline.jsonl'
$PhasePath = Join-Path $ArchiveDir $PhaseName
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

function Get-Sha1Hex([string] $text, [System.Text.Encoding] $encoding = $Latin1) {
    [Convert]::ToHexString([System.Security.Cryptography.SHA1]::HashData($encoding.GetBytes($text))).ToLowerInvariant()
}

function ConvertTo-NumberOrNull([string] $value) {
    if ($value -eq '') { return $null }
    [long]$value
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

# Splits log text into events in log order: complete BEGIN..END blocks and PHASE lines.
# $Consumed gets how many chars are done with: up to the BEGIN of a block still being written,
# else up to the last complete line. With $IsFinal (a backup log that no longer grows) the last
# line counts as complete. PHASE is written outside blocks, so one inside a block ends it.
function Get-XseEvents([string] $Text, [bool] $IsFinal, [string] $Source, [ref] $Consumed) {
    $events = [System.Collections.Generic.List[object]]::new()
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
        if ($body.StartsWith('PHASE|')) {
            if ($null -ne $cur) { Write-Warning "${Source}: export without END dropped: $($cur.Bodies[0])" }
            $cur = $null
            $events.Add(@{ Kind = 'phase'; Raw = $raw; Body = $body })
            continue
        }
        if ($body.StartsWith('BEGIN|')) {
            if ($null -ne $cur) { Write-Warning "${Source}: export without END dropped: $($cur.Bodies[0])" }
            $cur = @{ Kind = 'block'; Raw = [System.Collections.Generic.List[string]]::new(); Bodies = [System.Collections.Generic.List[string]]::new() }
            $curStart = $lineStart
        }
        if ($null -eq $cur) { continue }

        $cur.Raw.Add($raw)
        $cur.Bodies.Add($body)
        if ($body.StartsWith('END|')) {
            $events.Add($cur)
            $cur = $null
        }
    }

    if ($null -ne $cur -and $IsFinal) { Write-Warning "${Source}: export without END dropped: $($cur.Bodies[0])" }
    $Consumed.Value = if ($null -ne $cur -and -not $IsFinal) { $curStart } else { [Math]::Min($pos, $Text.Length) }
    , $events
}

function Get-CampaignDirName([string] $campaign) {
    if ($campaign -eq '') { return $UnknownCampaignDirName }
    ($campaign -replace $UnsafeNameChars, '-') + '-' + (Get-Sha1Hex $campaign $Utf8).Substring(0, $CampaignHashLength)
}

# phase.txt: first line is the current phase, then the newest PHASE line (decoded) if any.
function Set-Phase([string] $phase, [string] $line) {
    if ($phase -eq $script:Phase -and $line -eq $script:PhaseLine -and -not $script:PhaseUnsaved) { return }

    $script:Phase = $phase
    $script:PhaseLine = $line
    $text = "phase=$phase`n"
    if ($line) { $text += "$line`n" }
    # Same as latest.txt: a reader holding the file open can make the replace fail. Keep the
    # new state in memory and write it again with the next event.
    try {
        Write-FileAtomic $PhasePath $text
        $script:PhaseUnsaved = $false
    }
    catch {
        Write-Warning "$PhaseName not updated: $_"
        $script:PhaseUnsaved = $true
    }
}

function Save-Phase($PhaseEvent) {
    $key = Get-Sha1Hex $PhaseEvent.Raw
    if ($Seen.Contains($key)) { return }

    $line = Decode-Xse $PhaseEvent.Body
    [System.IO.File]::AppendAllText($SeenPath, "$key`n", $Utf8)
    [void]$Seen.Add($key)
    Write-Host "phase  $line"
    $fields = ConvertFrom-XseRecord $PhaseEvent.Body
    Set-Phase $fields['phase'] $line
}

function Save-Block($Block) {
    # The whole raw block, timestamps included, identifies one export; it is the same in
    # Launch.log and in the backup the game renames it to.
    $key = Get-Sha1Hex ($Block.Raw -join "`n")
    if ($Seen.Contains($key)) { return }

    $bodies = $Block.Bodies
    $begin = ConvertFrom-XseRecord $bodies[0]
    $campaignBody = $null
    foreach ($body in $bodies) {
        if ($body.StartsWith('CAMPAIGN|')) {
            $campaignBody = $body
            break
        }
    }

    # Exports without a CAMPAIGN line (format v1 to v6) all go to one folder.
    $campaign = $null
    $dirName = $LegacyDirName
    if ($null -ne $campaignBody) {
        $fields = ConvertFrom-XseRecord $campaignBody
        $campaign = Decode-Xse $fields['campaign']
        $dirName = Get-CampaignDirName $campaign
    }

    $hash = (Get-Sha1Hex ($bodies.GetRange(1, $bodies.Count - 2) -join "`n")).Substring(0, $HashLength)
    $decoded = [System.Text.StringBuilder]::new()
    foreach ($body in $bodies) { [void]$decoded.Append((Decode-Xse $body)).Append("`n") }
    $text = $decoded.ToString()

    $record = [ordered]@{
        campaign = $campaign
        load = ConvertTo-NumberOrNull $begin['load']
        load_kind = $begin['load_kind']
        seq = ConvertTo-NumberOrNull $begin['seq']
        date = $begin['date']
        history = ConvertTo-NumberOrNull $begin['history']
        trigger = $begin['trigger']
        screen = $begin['screen']
        rewind = ConvertTo-NumberOrNull $begin['rewind']
        campaign_changed = ConvertTo-NumberOrNull $begin['campaign_changed']
        file = $null
        dup_of = $null
    }
    if ($ByHash.ContainsKey($hash)) {
        $record.dup_of = $ByHash[$hash]
    }
    else {
        $load = if ($begin.ContainsKey('load')) { "_l$($begin['load'])" } else { '' }
        $name = '{0}_h{1}{2}_{3}.txt' -f ($begin['date'] -replace ':', '-'), $begin['history'], $load, $hash
        $dir = Join-Path $ArchiveDir $dirName
        New-Item -ItemType Directory -Force $dir | Out-Null
        Write-FileAtomic (Join-Path $dir $name) $text
        $record.file = "$dirName/$name"
    }

    [System.IO.File]::AppendAllText($TimelinePath, ($record | ConvertTo-Json -Compress) + "`n", $Utf8)
    [System.IO.File]::AppendAllText($SeenPath, "$key`n", $Utf8)
    [void]$Seen.Add($key)
    # Only now: if an append above failed, the retry must save the file again, not see a duplicate.
    if ($record.file) { $ByHash[$hash] = $record.file }
    if ($record.file) { Write-Host "saved  $($record.file)" } else { Write-Host "dup of $($record.dup_of)" }

    # A reader holding latest.txt open can make the replace fail; the next export rewrites it.
    $latestPaths = @(Join-Path $ArchiveDir $LatestName)
    if ($null -ne $campaign) { $latestPaths += Join-Path $ArchiveDir $dirName $LatestName }
    foreach ($path in $latestPaths) {
        try { Write-FileAtomic $path $text }
        catch { Write-Warning "$path not updated: $_" }
    }
    Set-Phase $StrategyPhase $script:PhaseLine
}

function Save-Events($Events) {
    foreach ($e in $Events) {
        if ($e.Kind -eq 'phase') { Save-Phase $e } else { Save-Block $e }
    }
}

function Read-BackupLogs {
    foreach ($file in Get-ChildItem -LiteralPath $LogDir -Filter $BackupLogFilter -File | Sort-Object Name) {
        $id = '{0}|{1}|{2}' -f $file.Name, $file.Length, $file.LastWriteTimeUtc.Ticks
        if ($BackupsDone.Contains($id)) { continue }

        $fs = Open-Log $file.FullName
        try { $text = Read-ToEnd $fs } finally { $fs.Dispose() }
        $consumed = 0
        $events = Get-XseEvents $text $true $file.Name ([ref]$consumed)
        Save-Events $events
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
    $events = Get-XseEvents $text $false $LiveLogName ([ref]$consumed)
    Save-Events $events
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

$Phase = ''
$PhaseLine = ''
$PhaseUnsaved = $false
if (Test-Path -LiteralPath $PhasePath) {
    $parts = [System.IO.File]::ReadAllText($PhasePath).TrimEnd("`n").Split([char]"`n", 2)
    $Phase = $parts[0] -replace '^phase=', ''
    if ($parts.Length -gt 1) { $PhaseLine = $parts[1] }
}

$BackupsDone = [System.Collections.Generic.HashSet[string]]::new()
$LiveHead = ''
$LiveOffset = 0L

while ($true) {
    # Backups first: on rotation the newest backup holds exports older than the new Launch.log.
    try {
        Read-BackupLogs
        Read-LiveLog
        # A phase change can be the last event for a whole mission; retry a failed write now.
        if ($PhaseUnsaved) { Set-Phase $Phase $PhaseLine }
    }
    catch {
        if ($Once) { throw }
        Write-Warning "Poll failed, retrying: $_"
    }
    if ($Once) { break }
    Start-Sleep -Seconds $PollSeconds
}
