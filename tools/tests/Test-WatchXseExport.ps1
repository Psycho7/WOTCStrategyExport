<#
  Tests for Watch-XseExport.ps1 with the synthetic watch-*.txt logs in this folder.
  Copies them under the system temp folder as Launch.log / Launch-backup-*.log and
  archives there too; nothing is written inside the repository.
  Usage:
    pwsh -File tools/tests/Test-WatchXseExport.ps1          # exit code 0 = all passed
    pwsh -File tools/tests/Test-WatchXseExport.ps1 -Keep    # keep the temp folder to inspect
  Takes about 20 seconds: the live-log steps wait for the watcher's polls.
#>
param([switch] $Keep)

$ErrorActionPreference = 'Stop'

$Watcher = Join-Path $PSScriptRoot '..' 'Watch-XseExport.ps1'
$Pwsh = (Get-Process -Id $PID).Path
$Root = Join-Path ([System.IO.Path]::GetTempPath()) "xse-watch-test-$([guid]::NewGuid().ToString('N'))"
$LogDir = Join-Path $Root 'logs'
$ArchiveDir = Join-Path $Root 'archive'
$LegacyDir = Join-Path $ArchiveDir 'legacy'
$TimelinePath = Join-Path $ArchiveDir 'timeline.jsonl'
$LivePath = Join-Path $LogDir 'Launch.log'
$WaitSeconds = 20
$Failures = [System.Collections.Generic.List[string]]::new()

function Assert([bool] $condition, [string] $message) {
    if ($condition) { Write-Host "ok   $message" } else { Write-Host "FAIL $message"; $Failures.Add($message) }
}

function Get-Sample([string] $name) {
    [System.IO.File]::ReadAllText((Join-Path $PSScriptRoot $name))
}

function Get-Timeline {
    if (-not (Test-Path -LiteralPath $TimelinePath)) { return @() }
    @(Get-Content -LiteralPath $TimelinePath | ForEach-Object { $_ | ConvertFrom-Json })
}

function Get-ArchivedFiles {
    @(Get-ChildItem -LiteralPath $LegacyDir -File -ErrorAction SilentlyContinue)
}

function Invoke-WatcherOnce {
    & $Pwsh -NoProfile -File $Watcher -Once -LogDir $LogDir -ArchiveDir $ArchiveDir | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Watcher -Once failed with exit code $LASTEXITCODE" }
}

function Wait-TimelineCount([int] $count) {
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    while ((Get-Timeline).Count -lt $count -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 250 }
}

New-Item -ItemType Directory -Force $LogDir | Out-Null
$watch = $null
try {
    # 1. Backups present at start, v1 and v6 (CRLF), go to legacy/; the v6 log repeats one export.
    [System.IO.File]::WriteAllText((Join-Path $LogDir 'Launch-backup-2026.12.16-08.00.00.log'), (Get-Sample 'watch-v1.txt'))
    [System.IO.File]::WriteAllText((Join-Path $LogDir 'Launch-backup-2026.12.16-08.30.00.log'), (Get-Sample 'watch-v6.txt').Replace("`n", "`r`n"))
    Invoke-WatcherOnce

    $timeline = Get-Timeline
    $files = Get-ArchivedFiles
    Assert ($timeline.Count -eq 4) 'backups: 4 complete exports in timeline (v1 export without END dropped)'
    Assert ($files.Count -eq 3) 'backups: 3 distinct exports archived'
    Assert (((Get-ChildItem -LiteralPath $ArchiveDir -Directory).Name -join ',') -eq 'legacy') 'backups: only legacy/ created'
    Assert ($timeline[2].dup_of -eq $timeline[1].file -and $null -eq $timeline[2].file) 'backups: repeated export recorded with dup_of'
    Assert ($timeline[2].history -eq 2003 -and $timeline[2].trigger -eq 'geoscape_open') 'backups: duplicate keeps its own history and trigger'
    Assert ($files.Name -contains ('2035-04-02T09-15_h2000_' + $timeline[1].file.Split('_')[-1])) 'backups: file name has date without colons and history'

    $latest = [System.IO.File]::ReadAllText((Join-Path $ArchiveDir 'latest.txt'))
    $newest = [System.IO.File]::ReadAllText((Join-Path $ArchiveDir $timeline[3].file))
    Assert ($latest -eq $newest) 'backups: latest.txt is the newest export'
    Assert ($latest.Contains([string][char]0x6D4B + [char]0x8BD5)) 'backups: escapes decoded'
    Assert (-not $latest.Contains("`r")) 'backups: CRLF input archived with LF'

    # 2. A rerun over the same logs adds nothing.
    Invoke-WatcherOnce
    Assert ((Get-Timeline).Count -eq 4 -and (Get-ArchivedFiles).Count -eq 3) 'rerun: no new files or timeline lines'

    # 3. Live log, polled by a running watcher: a block still being written waits for its END.
    [System.IO.File]::WriteAllText($LivePath, (Get-Sample 'watch-live-1.txt'))
    $watch = Start-Process $Pwsh -PassThru -RedirectStandardOutput (Join-Path $Root 'watch.out') -RedirectStandardError (Join-Path $Root 'watch.err') -ArgumentList @(
        '-NoProfile', '-File', $Watcher, '-LogDir', $LogDir, '-ArchiveDir', $ArchiveDir)
    Wait-TimelineCount 5
    Start-Sleep -Seconds 3
    Assert ((Get-Timeline).Count -eq 5) 'live: complete export archived, unfinished one held back'

    [System.IO.File]::AppendAllText($LivePath, (Get-Sample 'watch-live-2.txt'))
    Wait-TimelineCount 7
    $timeline = Get-Timeline
    Assert ($timeline.Count -eq 7 -and $timeline[5].history -eq 3004 -and $timeline[6].history -eq 3009) 'live: finished export and the next one archived in order'

    # 4. Rotation: the game writes one more export, renames Launch.log and starts a new one.
    [System.IO.File]::AppendAllText($LivePath, (Get-Sample 'watch-live-tail.txt'))
    Move-Item -LiteralPath $LivePath (Join-Path $LogDir 'Launch-backup-2026.12.16-09.00.00.log')
    [System.IO.File]::WriteAllText($LivePath, (Get-Sample 'watch-live-3.txt'))
    Wait-TimelineCount 9
    Start-Sleep -Seconds 3
    $timeline = Get-Timeline
    Assert ($timeline.Count -eq 9) 'rotation: tail of old log and new log archived, nothing twice'
    Assert ($timeline[7].history -eq 3012 -and $timeline[7].trigger -eq 'console') 'rotation: old log tail comes before the new log'
    Assert ($timeline[8].trigger -eq 'avenger_open') 'rotation: new log export archived'
    Assert ([string]::IsNullOrWhiteSpace((Get-Content -Raw (Join-Path $Root 'watch.err')))) 'live: watcher wrote nothing to stderr'

    $watch.Kill()
    $watch.WaitForExit()
    $watch = $null

    # 5. Restart over everything: still nothing new.
    Invoke-WatcherOnce
    $timeline = Get-Timeline
    $files = Get-ArchivedFiles
    Assert ($timeline.Count -eq 9 -and $files.Count -eq 8) 'restart: no new files or timeline lines'
    $named = @($timeline | Where-Object file | ForEach-Object file)
    Assert ($named.Count -eq 8 -and ($named | Sort-Object -Unique).Count -eq 8) 'restart: every archived file appears once in timeline'
}
finally {
    if ($null -ne $watch -and -not $watch.HasExited) { $watch.Kill() }
    if ($Keep) { Write-Host "Kept $Root" } else { Remove-Item -Recurse -Force -LiteralPath $Root }
}

if ($Failures.Count -gt 0) {
    Write-Host "$($Failures.Count) failed"
    exit 1
}
Write-Host 'All passed'
