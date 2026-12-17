<#
  Tests for Watch-XseExport.ps1 with the synthetic watch-*.txt logs in this folder.
  Copies them under the system temp folder as Launch.log / Launch-backup-*.log and
  archives there too; nothing is written inside the repository.
  Usage:
    pwsh -File tools/tests/Test-WatchXseExport.ps1          # exit code 0 = all passed
    pwsh -File tools/tests/Test-WatchXseExport.ps1 -Keep    # keep the temp folder to inspect
  Takes about 40 seconds: the live-log steps wait for the watcher's polls.
#>
param([switch] $Keep)

$ErrorActionPreference = 'Stop'

$Watcher = Join-Path $PSScriptRoot '..' 'Watch-XseExport.ps1'
$Pwsh = (Get-Process -Id $PID).Path
$Root = Join-Path ([System.IO.Path]::GetTempPath()) "xse-watch-test-$([guid]::NewGuid().ToString('N'))"
$WaitSeconds = 20
# Longer than the watcher's poll interval, to see that nothing more arrives.
$SettleSeconds = 3
$Failures = [System.Collections.Generic.List[string]]::new()

function Assert([bool] $condition, [string] $message) {
    if ($condition) { Write-Host "ok   $message" } else { Write-Host "FAIL $message"; $Failures.Add($message) }
}

# Each scenario gets its own log and archive folders.
function Use-Scenario([string] $name) {
    $script:ScenarioDir = Join-Path $Root $name
    $script:LogDir = Join-Path $ScenarioDir 'logs'
    $script:ArchiveDir = Join-Path $ScenarioDir 'archive'
    $script:TimelinePath = Join-Path $ArchiveDir 'timeline.jsonl'
    $script:LivePath = Join-Path $LogDir 'Launch.log'
    New-Item -ItemType Directory -Force $LogDir | Out-Null
}

function Get-Sample([string] $name) {
    [System.IO.File]::ReadAllText((Join-Path $PSScriptRoot $name))
}

function Get-Archived([string] $relativePath) {
    [System.IO.File]::ReadAllText((Join-Path $ArchiveDir $relativePath))
}

function Get-Timeline {
    if (-not (Test-Path -LiteralPath $TimelinePath)) { return @() }
    @(Get-Content -LiteralPath $TimelinePath | ForEach-Object { $_ | ConvertFrom-Json })
}

function Get-ArchivedFiles {
    @(Get-ChildItem -LiteralPath $ArchiveDir -Recurse -File | Where-Object Name -Match '_[0-9a-f]{12}\.txt$')
}

# Archive folders, without .watch (Windows lists it, Linux hides dot folders).
function Get-ArchiveDirNames {
    @((Get-ChildItem -LiteralPath $ArchiveDir -Directory).Name | Where-Object { -not $_.StartsWith('.') } | Sort-Object)
}

function Get-PhaseLines {
    @([System.IO.File]::ReadAllText((Join-Path $ArchiveDir 'phase.txt')).TrimEnd("`n").Split([char]"`n"))
}

function Invoke-WatcherOnce {
    & $Pwsh -NoProfile -File $Watcher -Once -LogDir $LogDir -ArchiveDir $ArchiveDir | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Watcher -Once failed with exit code $LASTEXITCODE" }
}

function Start-Watcher {
    Start-Process $Pwsh -PassThru -RedirectStandardOutput (Join-Path $ScenarioDir 'watch.out') -RedirectStandardError (Join-Path $ScenarioDir 'watch.err') -ArgumentList @(
        '-NoProfile', '-File', $Watcher, '-LogDir', $LogDir, '-ArchiveDir', $ArchiveDir)
}

function Stop-Watcher($process) {
    $process.Kill()
    $process.WaitForExit()
    Assert ([string]::IsNullOrWhiteSpace((Get-Content -Raw (Join-Path $ScenarioDir 'watch.err')))) 'live: watcher wrote nothing to stderr'
}

function Wait-TimelineCount([int] $count) {
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    while ((Get-Timeline).Count -lt $count -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 250 }
    Start-Sleep -Seconds $SettleSeconds
}

# Rotation as the game does it: the old log gets its last lines, is renamed, and a new one starts.
function Invoke-Rotation([string] $tailSample, [string] $backupName, [string] $newSample) {
    [System.IO.File]::AppendAllText($LivePath, (Get-Sample $tailSample))
    Move-Item -LiteralPath $LivePath (Join-Path $LogDir $backupName)
    [System.IO.File]::WriteAllText($LivePath, (Get-Sample $newSample))
}

$Test = [string][char]0x6D4B + [char]0x8BD5
$CampaignA = '12/01/2026 10:00:00'
$CampaignB = '2026/12/5 ' + [char]0x4E0B + [char]0x5348 + ' 3:04:05'
# Expected names: unsafe characters and spaces to "-", then the first 8 hex of SHA1(UTF-8 start time).
$CampaignDirA = '12-01-2026-10-00-00-39107d3d'
$CampaignDirB = '2026-12-5-' + [char]0x4E0B + [char]0x5348 + '-3-04-05-feb34fbd'

$watch = $null
try {
    # Backups, live log, rotation ----------------------------------------------------------------
    Use-Scenario 'logs'

    # 1. Backups present at start (the second with CRLF): one export without END, one repeated.
    [System.IO.File]::WriteAllText((Join-Path $LogDir 'Launch-backup-2026.12.16-08.00.00.log'), (Get-Sample 'watch-backup-1.txt'))
    [System.IO.File]::WriteAllText((Join-Path $LogDir 'Launch-backup-2026.12.16-08.30.00.log'), (Get-Sample 'watch-backup-2.txt').Replace("`n", "`r`n"))
    Invoke-WatcherOnce

    $timeline = Get-Timeline
    $files = Get-ArchivedFiles
    Assert ($timeline.Count -eq 4) 'backups: 4 complete exports in timeline (export without END dropped)'
    Assert ($files.Count -eq 3) 'backups: 3 distinct exports archived'
    Assert (((Get-ArchiveDirNames) -join ',') -eq $CampaignDirA) 'backups: only the campaign folder created'
    Assert ($timeline[2].dup_of -eq $timeline[1].file -and $null -eq $timeline[2].file) 'backups: repeated export recorded with dup_of'
    Assert ($timeline[2].history -eq 2003 -and $timeline[2].trigger -eq 'geoscape_open') 'backups: duplicate keeps its own history and trigger'
    Assert ($files.Name -contains ('2035-04-02T09-15_h2000_l1_' + $timeline[1].file.Split('_')[-1])) 'backups: file name has date without colons, history and load'

    $latest = Get-Archived 'latest.txt'
    Assert ($latest -eq (Get-Archived $timeline[3].file)) 'backups: latest.txt is the newest export'
    Assert ($latest.Contains($Test)) 'backups: escapes decoded'
    Assert (-not $latest.Contains("`r")) 'backups: CRLF input archived with LF'
    Assert ((Get-PhaseLines) -join '|' -eq 'phase=strategy') 'backups: phase.txt says strategy, no PHASE line seen'

    # 2. A rerun over the same logs adds nothing.
    Invoke-WatcherOnce
    Assert ((Get-Timeline).Count -eq 4 -and (Get-ArchivedFiles).Count -eq 3) 'rerun: no new files or timeline lines'

    # 3. Live log, polled by a running watcher: a block still being written waits for its END.
    [System.IO.File]::WriteAllText($LivePath, (Get-Sample 'watch-live-1.txt'))
    $watch = Start-Watcher
    Wait-TimelineCount 5
    Assert ((Get-Timeline).Count -eq 5) 'live: complete export archived, unfinished one held back'

    [System.IO.File]::AppendAllText($LivePath, (Get-Sample 'watch-live-2.txt'))
    Wait-TimelineCount 7
    $timeline = Get-Timeline
    Assert ($timeline.Count -eq 7 -and $timeline[5].history -eq 3004 -and $timeline[6].history -eq 3009) 'live: finished export and the next one archived in order'

    # 4. Rotation: the game writes one more export, renames Launch.log and starts a new one.
    Invoke-Rotation 'watch-live-tail.txt' 'Launch-backup-2026.12.16-09.00.00.log' 'watch-live-3.txt'
    Wait-TimelineCount 9
    $timeline = Get-Timeline
    Assert ($timeline.Count -eq 9) 'rotation: tail of old log and new log archived, nothing twice'
    Assert ($timeline[7].history -eq 3012 -and $timeline[7].trigger -eq 'console') 'rotation: old log tail comes before the new log'
    Assert ($timeline[8].trigger -eq 'avenger_open') 'rotation: new log export archived'
    Stop-Watcher $watch
    $watch = $null

    # 5. Restart over everything: still nothing new.
    Invoke-WatcherOnce
    $timeline = Get-Timeline
    Assert ($timeline.Count -eq 9 -and (Get-ArchivedFiles).Count -eq 8) 'restart: no new files or timeline lines'
    $named = @($timeline | Where-Object file | ForEach-Object file)
    Assert ($named.Count -eq 8 -and ($named | Sort-Object -Unique).Count -eq 8) 'restart: every archived file appears once in timeline'

    # Campaigns and PHASE ------------------------------------------------------------------------
    Use-Scenario 'campaigns'

    # 6. One finished session of campaign A: empty campaign, SKIP, PHASE, back from tactical,
    #    then an older save loaded (rewind=1) whose content repeats an earlier export.
    [System.IO.File]::WriteAllText((Join-Path $LogDir 'Launch-backup-2026.12.17-10.00.00.log'), (Get-Sample 'watch-campaign-backup.txt'))
    Invoke-WatcherOnce

    $timeline = Get-Timeline
    $dirs = Get-ArchiveDirNames
    Assert ($timeline.Count -eq 5 -and (Get-ArchivedFiles).Count -eq 4) 'campaigns: 5 exports, 4 distinct'
    Assert (($dirs -join ',') -eq "$CampaignDirA,unknown-campaign") 'campaigns: campaign folder from start time; empty campaign in unknown-campaign/'
    Assert ($timeline[0].file -like 'unknown-campaign/2035-06-01T08-00_h4000_l0_*.txt' -and $timeline[0].campaign -eq '') 'campaigns: empty campaign export'
    Assert ($timeline[1].file -like "$CampaignDirA/2035-06-01T10-00_h5000_l1_*.txt") 'campaigns: file name has date, history and load'
    $r = $timeline[1]
    Assert ($r.campaign -eq $CampaignA -and $r.load -eq 1 -and $r.load_kind -eq 'save' -and $r.seq -eq 2 -and $r.screen -eq 'UIFacilityGrid' -and $r.rewind -eq 0 -and $r.campaign_changed -eq 1) 'campaigns: timeline fields from BEGIN and CAMPAIGN'
    Assert ($timeline[3].load_kind -eq 'from_tactical' -and $timeline[3].load -eq 2) 'campaigns: back from tactical'
    Assert ($timeline[4].rewind -eq 1 -and $timeline[4].dup_of -eq $timeline[2].file -and $null -eq $timeline[4].file) 'campaigns: rewind to an earlier state recorded as a duplicate'
    Assert ((Get-Archived 'latest.txt') -eq (Get-Archived "$CampaignDirA/latest.txt") -and (Get-Archived 'latest.txt').StartsWith('BEGIN|v=10|seq=6|')) 'campaigns: global and campaign latest.txt are the newest export'
    Assert ((Get-Archived 'unknown-campaign/latest.txt').StartsWith('BEGIN|v=10|seq=1|')) 'campaigns: unknown-campaign/latest.txt'
    $phase = Get-PhaseLines
    Assert ($phase[0] -eq 'phase=strategy' -and $phase[1].StartsWith("PHASE|phase=tactical|seq=4|campaign=$CampaignA|")) 'campaigns: export after PHASE means strategy, PHASE line kept'

    Invoke-WatcherOnce
    Assert ((Get-Timeline).Count -eq 5 -and (Get-ArchivedFiles).Count -eq 4) 'campaigns rerun: no new files or timeline lines'

    # 7. Second session, live: new campaign B goes tactical.
    [System.IO.File]::WriteAllText($LivePath, (Get-Sample 'watch-campaign-live-1.txt'))
    $watch = Start-Watcher
    Wait-TimelineCount 6
    $timeline = Get-Timeline
    $phase = Get-PhaseLines
    Assert ($timeline.Count -eq 6 -and $timeline[5].file -like "$CampaignDirB/*_l1_*.txt" -and $timeline[5].campaign -eq $CampaignB) 'campaigns live: second campaign gets its own folder'
    Assert ($phase[0] -eq 'phase=tactical' -and $phase[1] -eq "PHASE|phase=tactical|seq=2|campaign=$CampaignB|date=2035-03-01T07:30|mission=Operation $Test|mission_id=12") 'campaigns live: PHASE makes phase.txt tactical, line decoded'

    # 8. Back to strategy, then a save of campaign A is loaded.
    [System.IO.File]::AppendAllText($LivePath, (Get-Sample 'watch-campaign-live-2.txt'))
    Wait-TimelineCount 8
    $timeline = Get-Timeline
    $phase = Get-PhaseLines
    Assert ($timeline.Count -eq 8 -and $timeline[7].campaign_changed -eq 1 -and $timeline[7].file -like "$CampaignDirA/*") 'campaigns live: switch back to campaign A'
    Assert ($phase[0] -eq 'phase=strategy' -and $phase[1].Contains('seq=2')) 'campaigns live: export after PHASE means strategy again'
    Assert ((Get-Archived "$CampaignDirB/latest.txt").StartsWith('BEGIN|v=10|seq=3|')) 'campaigns live: campaign B latest.txt kept when A exports'

    # 9. Rotation with a PHASE as the old log's last line. The new process restarts seq at 1,
    #    and its first export repeats the content of the previous one.
    Invoke-Rotation 'watch-campaign-live-tail.txt' 'Launch-backup-2026.12.17-11.00.00.log' 'watch-campaign-live-3.txt'
    Wait-TimelineCount 9
    $timeline = Get-Timeline
    $phase = Get-PhaseLines
    Assert ($timeline.Count -eq 9 -and $timeline[8].seq -eq 1 -and $timeline[8].dup_of -eq $timeline[7].file) 'campaigns rotation: new log export archived as duplicate'
    Assert ($phase[0] -eq 'phase=strategy' -and $phase[1].StartsWith('PHASE|phase=tactical|seq=5|')) 'campaigns rotation: old log PHASE seen, then strategy despite the lower seq'
    Stop-Watcher $watch
    $watch = $null

    # 10. Restart over everything: still nothing new, phase.txt unchanged.
    $phaseBefore = Get-Archived 'phase.txt'
    Invoke-WatcherOnce
    Assert ((Get-Timeline).Count -eq 9 -and (Get-ArchivedFiles).Count -eq 7) 'campaigns restart: no new files or timeline lines'
    Assert ((Get-Archived 'phase.txt') -eq $phaseBefore) 'campaigns restart: phase.txt unchanged'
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
