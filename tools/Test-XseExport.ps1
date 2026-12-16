#Requires -Version 7.0
<#
  Check the WOTCStrategyExport lines of a Launch.log against the field spec in
  XseExportSpec.json:
    - BEGIN / END pairing (by the version's pairing field), END lines;
    - record types, field names, required fields;
    - escaping (\uXXXX, \n, \\ only; no raw non-ASCII or '=' outside ENCTEST raw);
    - SECTION counts;
    - references between records (ids, room ids, ...).
  Lines of other mods are ignored. Exports of a version the spec does not define
  (v1 to v6, or no v at all) are skipped with a note and are not errors.

  Usage:
    pwsh -File Test-XseExport.ps1                    # the game's Launch.log (Windows)
    pwsh -File Test-XseExport.ps1 -LogPath <file>    # any log, e.g. a Launch-backup-*.log
  Exit code: 0 = no errors, 1 = errors found.
#>
param(
    [string] $LogPath,
    [string] $SpecPath = (Join-Path $PSScriptRoot 'XseExportSpec.json')
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

# "[0035.89] XSE: XSE|RECORD|key=value|..." (the timestamp can be turned off in the engine)
$XseLinePattern = '^(?:\[[^\]]*\] )?XSE: XSE\|(.*)$'
# Printable ASCII except '\' and '=', or one of the escapes \uXXXX, \n, \\
$EscapedValuePattern = '^(?:[\x20-\x7E-[\\=]]|\\u[0-9A-Fa-f]{4}|\\n|\\\\)*$'
$Latin1CodePage = 28591
$Ordinal = [System.StringComparer]::Ordinal

function New-StringSet([object[]] $Items) {
    $set = [System.Collections.Generic.HashSet[string]]::new($Ordinal)
    foreach ($item in $Items) {
        if ($null -ne $item) { [void]$set.Add([string]$item) }
    }
    return , $set
}

function New-Dictionary {
    return , [System.Collections.Generic.Dictionary[string, object]]::new($Ordinal)
}

function Split-RefTarget([string] $Target) {
    $parts = $Target.Split('.')
    return [pscustomobject]@{ Record = $parts[0]; Field = $parts[1]; Key = $Target }
}

# Field sets that depend on the value of one field (e.g. SKIP by reason). Each case adds
# its fields to the record's own; the case "" applies when the field is absent.
function ConvertTo-Variants($Raw, [string[]] $BaseRequired, [object[]] $BaseFields) {
    if ($null -eq $Raw) {
        return $null
    }
    $cases = New-Dictionary
    $allFields = @($BaseFields)
    foreach ($value in $Raw['cases'].Keys) {
        $c = $Raw['cases'][$value]
        $caseFields = @($c['required']) + @($c['optional'])
        $cases[$value] = [pscustomobject]@{
            Required = [string[]](@($BaseRequired) + @($c['required']))
            Allowed  = New-StringSet (@($BaseFields) + $caseFields)
        }
        $allFields += $caseFields
    }
    return [pscustomobject]@{ Field = $Raw['field']; Cases = $cases; Allowed = (New-StringSet $allFields) }
}

# One version of the spec, with case-sensitive lookups.
function ConvertTo-VersionSpec($Raw) {
    $records = New-Dictionary
    foreach ($name in $Raw['records'].Keys) {
        $r = $Raw['records'][$name]
        $required = [string[]]@($r['required'])
        $fields = @($r['required']) + @($r['optional'])
        $records[$name] = [pscustomobject]@{
            Scope    = $r['scope']
            Required = $required
            Allowed  = New-StringSet $fields
            Raw      = New-StringSet @($r['raw'])
            Variants = ConvertTo-Variants $r['variants'] $required $fields
        }
    }

    $sections = New-Dictionary
    foreach ($name in $Raw['sections'].Keys) {
        $sections[$name] = [string[]]@($Raw['sections'][$name])
    }

    $refs = @(foreach ($ref in $Raw['refs']) {
        $from = Split-RefTarget $ref['from']
        [pscustomobject]@{
            Record  = $from.Record
            Field   = $from.Field
            Key     = $from.Key
            Targets = @($ref['to'] | ForEach-Object { Split-RefTarget $_ })
            IsList  = [bool]$ref['list']
            Allow   = New-StringSet @($ref['allow'])
        }
    })

    return [pscustomobject]@{
        PairField = $Raw['pairField']
        Records   = $records
        Sections  = $sections
        Refs      = $refs
    }
}

function Read-XseRecord([string] $Payload) {
    $parts = $Payload.Split('|')
    $fields = [System.Collections.Generic.Dictionary[string, string]]::new($Ordinal)
    $problems = [System.Collections.Generic.List[string]]::new()
    for ($i = 1; $i -lt $parts.Length; $i++) {
        $eq = $parts[$i].IndexOf('=')
        if ($eq -le 0) {
            $problems.Add("malformed field '$($parts[$i])' (expected key=value)")
            continue
        }
        $key = $parts[$i].Substring(0, $eq)
        if ($fields.ContainsKey($key)) {
            $problems.Add("duplicate field '$key'")
            continue
        }
        $fields[$key] = $parts[$i].Substring($eq + 1)
    }
    return [pscustomobject]@{ Record = $parts[0]; Fields = $fields; Problems = $problems }
}

function Get-Field($Rec, [string] $Key) {
    $value = $null
    if ($Rec.Fields.TryGetValue($Key, [ref]$value)) {
        return $value
    }
    return $null
}

function Add-Error($Errors, [int] $Line, [string] $Message) {
    $Errors.Add([pscustomobject]@{ Line = $Line; Message = $Message })
}

# $null if the value is escaped correctly, otherwise what is wrong with it.
function Get-EscapeProblem([string] $Value) {
    if ($Value -cmatch $EscapedValuePattern) {
        return $null
    }

    for ($i = 0; $i -lt $Value.Length; $i++) {
        $c = $Value[$i]
        if ($c -eq [char]'\') {
            $rest = $Value.Substring($i)
            if ($rest -cmatch '^\\u[0-9A-Fa-f]{4}') {
                $i += 5
                continue
            }
            if ($rest.StartsWith('\n', 'Ordinal') -or $rest.StartsWith('\\', 'Ordinal')) {
                $i += 1
                continue
            }
            return "invalid escape '$($rest.Substring(0, [Math]::Min(6, $rest.Length)))'"
        }
        $code = [int]$c
        if ($code -lt 0x20 -or $code -gt 0x7E) {
            return ('raw non-ASCII or control character 0x{0:X2}' -f $code)
        }
        if ($c -eq [char]'=') {
            return "unescaped '='"
        }
    }
    return $null
}

function Test-XseRecord($Spec, $Rec, [string] $Scope, [int] $Line, $Errors) {
    $name = $Rec.Record
    foreach ($problem in $Rec.Problems) {
        Add-Error $Errors $Line "${name}: $problem"
    }

    if (-not $Spec.Records.ContainsKey($name)) {
        Add-Error $Errors $Line "unknown record type '$name'"
        return
    }
    $def = $Spec.Records[$name]
    if ($def.Scope -ne $Scope) {
        $where = ($Scope -eq 'block') ? 'inside' : 'outside'
        Add-Error $Errors $Line "$name is not allowed $where an export block"
    }

    $allowed = $def.Allowed
    $required = $def.Required
    if ($null -ne $def.Variants) {
        $selector = Get-Field $Rec $def.Variants.Field
        $caseKey = ($null -eq $selector) ? '' : $selector
        if ($def.Variants.Cases.ContainsKey($caseKey)) {
            $allowed = $def.Variants.Cases[$caseKey].Allowed
            $required = $def.Variants.Cases[$caseKey].Required
        }
        else {
            if ($null -ne $selector) {
                Add-Error $Errors $Line "${name}: unknown $($def.Variants.Field) '$selector'"
            }
            $allowed = $def.Variants.Allowed
        }
    }

    foreach ($key in $Rec.Fields.Keys) {
        if (-not $allowed.Contains($key)) {
            Add-Error $Errors $Line "${name}: unknown field '$key'"
            continue
        }
        if ($def.Raw.Contains($key)) {
            continue
        }
        $problem = Get-EscapeProblem $Rec.Fields[$key]
        if ($problem) {
            Add-Error $Errors $Line "${name}: field '$key': $problem"
        }
    }

    $missing = @($required | Where-Object { -not $Rec.Fields.ContainsKey($_) })
    if ($missing.Count -gt 0) {
        Add-Error $Errors $Line "${name}: missing required field(s): $($missing -join ', ')"
    }
}

function Test-SectionCounts($Block) {
    $current = $null
    foreach ($entry in $Block.Records) {
        $name = $entry.Rec.Record
        if ($name -ceq 'SECTION' -or $name -ceq 'END') {
            if ($null -ne $current -and $current.Tally -ne $current.Count) {
                Add-Error $Block.Errors $current.Line ("SECTION {0}: count={1} but {2} counted record(s) ({3})" -f
                    $current.Name, $current.Count, $current.Tally, ($current.CountedNames -join ', '))
            }
            $current = $null
            if ($name -ceq 'END') {
                break
            }
            $current = Open-Section $Block $entry
            continue
        }
        if ($null -ne $current -and $current.Counted.Contains($name)) {
            $current.Tally++
        }
    }
}

# Count state for one SECTION line, or $null if its count cannot be checked.
function Open-Section($Block, $Entry) {
    $sectionName = Get-Field $Entry.Rec 'name'
    $count = Get-Field $Entry.Rec 'count'
    if ($null -eq $sectionName -or $null -eq $count) {
        return $null
    }
    if (-not $Block.Spec.Sections.ContainsKey($sectionName)) {
        Add-Error $Block.Errors $Entry.Line "SECTION: unknown section '$sectionName'"
        return $null
    }
    if ($count -cnotmatch '^\d+$') {
        Add-Error $Block.Errors $Entry.Line "SECTION ${sectionName}: count '$count' is not a number"
        return $null
    }
    $countedNames = $Block.Spec.Sections[$sectionName]
    return [pscustomobject]@{
        Name         = $sectionName
        Line         = $Entry.Line
        Count        = [int]$count
        Tally        = 0
        CountedNames = $countedNames
        Counted      = New-StringSet $countedNames
    }
}

function Test-References($Block) {
    $index = New-Dictionary
    foreach ($ref in $Block.Spec.Refs) {
        foreach ($target in $ref.Targets) {
            if (-not $index.ContainsKey($target.Key)) {
                $index[$target.Key] = [pscustomobject]@{ Target = $target; Values = (New-StringSet @()) }
            }
        }
    }
    foreach ($entry in $Block.Records) {
        foreach ($item in $index.Values) {
            if ($entry.Rec.Record -cne $item.Target.Record) {
                continue
            }
            $value = Get-Field $entry.Rec $item.Target.Field
            if ($null -ne $value) {
                [void]$item.Values.Add($value)
            }
        }
    }

    foreach ($ref in $Block.Spec.Refs) {
        $targetText = ($ref.Targets | ForEach-Object { $_.Key }) -join ' or '
        foreach ($entry in $Block.Records) {
            if ($entry.Rec.Record -cne $ref.Record) {
                continue
            }
            $value = Get-Field $entry.Rec $ref.Field
            if ($null -eq $value) {
                continue
            }
            $values = $ref.IsList ? @($value.Split(',') | Where-Object { $_ -ne '' }) : @($value)
            foreach ($v in $values) {
                if ($ref.Allow.Contains($v)) {
                    continue
                }
                $found = $false
                foreach ($target in $ref.Targets) {
                    if ($index[$target.Key].Values.Contains($v)) {
                        $found = $true
                        break
                    }
                }
                if (-not $found) {
                    Add-Error $Block.Errors $entry.Line "$($ref.Key)=$v matches no $targetText"
                }
            }
        }
    }
}

# Checks that need the whole block: END fields, SECTION counts, references.
function Test-XseBlock($Block, $EndRec, [int] $EndLine) {
    $field = $Block.PairField
    $endValue = Get-Field $EndRec $field
    if ($null -ne $endValue -and $null -ne $Block.PairValue -and $endValue -cne $Block.PairValue) {
        Add-Error $Block.Errors $EndLine "END $field=$endValue does not match BEGIN $field=$($Block.PairValue)"
    }

    $lines = Get-Field $EndRec 'lines'
    if ($null -ne $lines) {
        if ($lines -cnotmatch '^\d+$') {
            Add-Error $Block.Errors $EndLine "END lines '$lines' is not a number"
        }
        elseif ([int]$lines -ne $Block.XseLines) {
            Add-Error $Block.Errors $EndLine "END lines=$lines but the block has $($Block.XseLines) XSE lines"
        }
    }

    Test-SectionCounts $Block
    Test-References $Block
}

function New-Block($BeginRec, [int] $Line) {
    $version = Get-Field $BeginRec 'v'
    $block = [pscustomobject]@{
        Line      = $Line
        Version   = $version
        Trigger   = Get-Field $BeginRec 'trigger'
        PairField = $null
        PairValue = $null
        Status    = 'checked'
        Spec      = $null
        XseLines  = 1
        Records   = [System.Collections.Generic.List[object]]::new()
        Errors    = [System.Collections.Generic.List[object]]::new()
    }

    if ($null -eq $version -or -not $Versions.ContainsKey($version)) {
        $block.Status = 'unsupported'
        return $block
    }
    $block.Spec = $Versions[$version]
    $block.PairField = $block.Spec.PairField
    $block.PairValue = Get-Field $BeginRec $block.PairField
    return $block
}

function Format-BlockReport($Block) {
    $desc = "v$($Block.Version), $($Block.PairField)=$($Block.PairValue), trigger=$($Block.Trigger)"
    if ($Block.Errors.Count -eq 0) {
        return "Block at line $($Block.Line) ($desc): OK"
    }
    "Block at line $($Block.Line) ($desc): $($Block.Errors.Count) error(s)"
    foreach ($e in ($Block.Errors | Sort-Object Line -Stable)) {
        "  ERROR line $($e.Line): $($e.Message)"
    }
}

# Version that applies to an XSE line outside any block: the previous export's,
# else the next one's, else the newest in the spec.
function Get-ContextVersion([int] $Line) {
    $next = $null
    $prev = $null
    foreach ($b in $Begins) {
        if ($b.Line -lt $Line) {
            $prev = $b
        }
        elseif ($null -eq $next) {
            $next = $b
        }
    }
    if ($null -ne $prev) {
        return $prev.Version
    }
    if ($null -ne $next) {
        return $next.Version
    }
    return $LatestVersion
}

if (-not $LogPath) {
    # The game writes under the user's Documents folder, wherever it is redirected (OneDrive).
    $docs = [Environment]::GetFolderPath('MyDocuments')
    if (-not $docs) {
        throw 'No default Launch.log location on this system: pass -LogPath.'
    }
    $LogPath = Join-Path $docs 'my games' 'XCOM2 War of the Chosen' 'XComGame' 'Logs' 'Launch.log'
}
# .NET resolves relative paths against the process directory, not the current location.
$LogPath = Convert-Path -LiteralPath $LogPath

$specJson = Get-Content -LiteralPath $SpecPath -Raw | ConvertFrom-Json -AsHashtable
$Versions = New-Dictionary
foreach ($v in $specJson['versions'].Keys) {
    $Versions[$v] = ConvertTo-VersionSpec $specJson['versions'][$v]
}
$LatestVersion = [string](@($Versions.Keys | ForEach-Object { [int]$_ }) | Measure-Object -Maximum).Maximum

# The game keeps Launch.log open: read with shared access. Latin-1 maps each byte to one
# char, so any byte above 0x7E shows up as non-ASCII whatever the log's real encoding.
$fs = [System.IO.File]::Open($LogPath, 'Open', 'Read', 'ReadWrite')
try {
    $reader = [System.IO.StreamReader]::new($fs, [System.Text.Encoding]::GetEncoding($Latin1CodePage), $false)
    $text = $reader.ReadToEnd()
}
finally {
    $fs.Dispose()
}
$lines = $text -split "`r?`n"

$xseLines = [System.Collections.Generic.List[object]]::new()
$Begins = [System.Collections.Generic.List[object]]::new()
for ($i = 0; $i -lt $lines.Length; $i++) {
    $m = [regex]::Match($lines[$i], $XseLinePattern)
    if (-not $m.Success) {
        continue
    }
    $rec = Read-XseRecord $m.Groups[1].Value
    $xseLines.Add([pscustomobject]@{ Line = $i + 1; Rec = $rec })
    if ($rec.Record -ceq 'BEGIN') {
        $Begins.Add([pscustomobject]@{ Line = $i + 1; Version = (Get-Field $rec 'v') })
    }
}

"Checking $LogPath"
"Spec: $SpecPath"

$outsideErrors = [System.Collections.Generic.List[object]]::new()
$totalErrors = 0
$checkedCount = 0
$skippedCount = 0
$cur = $null

foreach ($x in $xseLines) {
    $rec = $x.Rec
    $line = $x.Line

    if ($rec.Record -ceq 'BEGIN') {
        if ($null -ne $cur -and $cur.Status -ne 'unsupported') {
            Add-Error $cur.Errors $cur.Line "BEGIN without END (next BEGIN at line $line)"
            Format-BlockReport $cur
            $totalErrors += $cur.Errors.Count
        }

        $cur = New-Block $rec $line
        if ($cur.Status -eq 'unsupported') {
            $label = ($null -eq $cur.Version) ? 'export without v' : "v$($cur.Version) export"
            "NOTE line ${line}: ${label}: unsupported version, skipped"
            $skippedCount++
            continue
        }
        $checkedCount++
        Test-XseRecord $cur.Spec $rec 'block' $line $cur.Errors
        $cur.Records.Add($x)
        continue
    }

    if ($null -eq $cur) {
        if ($rec.Record -ceq 'END') {
            Add-Error $outsideErrors $line 'END without BEGIN'
            continue
        }
        $version = Get-ContextVersion $line
        if ($null -ne $version -and $Versions.ContainsKey($version)) {
            Test-XseRecord $Versions[$version] $rec 'outside' $line $outsideErrors
        }
        continue
    }

    if ($cur.Status -eq 'unsupported') {
        if ($rec.Record -ceq 'END') {
            $cur = $null
        }
        continue
    }

    $cur.XseLines++
    Test-XseRecord $cur.Spec $rec 'block' $line $cur.Errors
    $cur.Records.Add($x)
    if ($rec.Record -ceq 'END') {
        Test-XseBlock $cur $rec $line
        Format-BlockReport $cur
        $totalErrors += $cur.Errors.Count
        $cur = $null
    }
}

if ($null -ne $cur -and $cur.Status -ne 'unsupported') {
    Add-Error $cur.Errors $cur.Line 'BEGIN without END (end of file)'
    Format-BlockReport $cur
    $totalErrors += $cur.Errors.Count
}

if ($outsideErrors.Count -gt 0) {
    "Outside export blocks: $($outsideErrors.Count) error(s)"
    foreach ($e in ($outsideErrors | Sort-Object Line -Stable)) {
        "  ERROR line $($e.Line): $($e.Message)"
    }
    $totalErrors += $outsideErrors.Count
}

if ($checkedCount -eq 0 -and $skippedCount -eq 0) {
    'No XSE export found.'
}
"Summary: $checkedCount export(s) checked, $skippedCount skipped (unsupported version), $totalErrors error(s)"
exit (($totalErrors -gt 0) ? 1 : 0)
