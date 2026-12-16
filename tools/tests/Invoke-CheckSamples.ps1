#Requires -Version 7.0
<#
  Run Test-XseExport.ps1 on every check-*.txt sample in this folder and compare the
  result with the expectations written at the bottom of each sample:
    # expect-exit <code>
    # expect-error <line> <text>    an ERROR on that line whose message contains <text>
    # expect-note <line> <text>     a NOTE on that line whose message contains <text>
  Every ERROR and NOTE the checker prints must be expected. Each sample runs twice:
  as written (LF) and with mixed CRLF / LF line endings.

  Usage:
    pwsh -File tools/tests/Invoke-CheckSamples.ps1
  Exit code: 0 = all samples pass, 1 = a sample failed.
#>

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$Checker = Join-Path $PSScriptRoot '..' 'Test-XseExport.ps1'
$Pwsh = (Get-Process -Id $PID).Path

function Read-Expectations([string[]] $Lines) {
    $exit = $null
    $items = [System.Collections.Generic.List[object]]::new()
    foreach ($l in $Lines) {
        if ($l -cmatch '^# expect-exit (\d+)$') {
            $exit = [int]$Matches[1]
        }
        elseif ($l -cmatch '^# expect-(error|note) (\d+) (.+)$') {
            $items.Add([pscustomobject]@{ Kind = $Matches[1].ToUpperInvariant(); Line = [int]$Matches[2]; Text = $Matches[3] })
        }
    }
    return [pscustomobject]@{ Exit = $exit; Items = $items }
}

# List of problems; empty when the checker output matches the expectations.
function Compare-CheckerOutput($Expected, [string[]] $Output, [int] $ExitCode) {
    $problems = [System.Collections.Generic.List[string]]::new()
    if ($null -eq $Expected.Exit) {
        $problems.Add('sample has no "# expect-exit" line')
    }
    elseif ($ExitCode -ne $Expected.Exit) {
        $problems.Add("exit code $ExitCode, expected $($Expected.Exit)")
    }

    $actual = [System.Collections.Generic.List[object]]::new()
    foreach ($o in $Output) {
        if ($o -cmatch '^\s*(ERROR|NOTE) line (\d+): (.*)$') {
            $actual.Add([pscustomobject]@{ Kind = $Matches[1]; Line = [int]$Matches[2]; Text = $Matches[3] })
        }
    }

    foreach ($e in $Expected.Items) {
        $hit = $actual | Where-Object { $_.Kind -ceq $e.Kind -and $_.Line -eq $e.Line -and $_.Text.Contains($e.Text, 'Ordinal') } | Select-Object -First 1
        if ($null -eq $hit) {
            $problems.Add("missing $($e.Kind) line $($e.Line): $($e.Text)")
            continue
        }
        [void]$actual.Remove($hit)
    }
    foreach ($a in $actual) {
        $problems.Add("unexpected $($a.Kind) line $($a.Line): $($a.Text)")
    }
    return , $problems
}

# Same lines with CRLF on every other line. A Windows checkout (core.autocrlf) may already
# have CRLF in the sample, so split on either ending, or the CRLF lines would get "\r\r\n".
function Write-MixedLineEndings([string] $Source, [string] $Target) {
    $text = [System.IO.File]::ReadAllText($Source)
    $lines = $text -split "`r?`n"
    $sb = [System.Text.StringBuilder]::new()
    for ($i = 0; $i -lt $lines.Length; $i++) {
        [void]$sb.Append($lines[$i])
        if ($i -lt $lines.Length - 1) {
            [void]$sb.Append((($i % 2) -eq 0) ? "`r`n" : "`n")
        }
    }
    [System.IO.File]::WriteAllText($Target, $sb.ToString())
}

$failed = 0
$samples = Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'check-*.txt' | Sort-Object Name
$mixed = Join-Path ([System.IO.Path]::GetTempPath()) "xse-check-mixed-$PID.txt"
try {
    foreach ($sample in $samples) {
        $expected = Read-Expectations ([System.IO.File]::ReadAllLines($sample.FullName))
        Write-MixedLineEndings $sample.FullName $mixed

        foreach ($run in @(@{ Name = 'LF'; Path = $sample.FullName }, @{ Name = 'mixed'; Path = $mixed })) {
            $output = & $Pwsh -NoProfile -File $Checker -LogPath $run.Path
            $problems = Compare-CheckerOutput $expected $output $LASTEXITCODE
            if ($problems.Count -eq 0) {
                "PASS $($sample.Name) ($($run.Name))"
                continue
            }
            $failed++
            "FAIL $($sample.Name) ($($run.Name))"
            foreach ($p in $problems) {
                "  $p"
            }
        }
    }
}
finally {
    Remove-Item -LiteralPath $mixed -ErrorAction SilentlyContinue
}

"$($samples.Count) sample(s), $failed failed run(s)"
exit (($failed -gt 0) ? 1 : 0)
