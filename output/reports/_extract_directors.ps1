[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$ErrorActionPreference='Stop'
$f='C:\Users\Administrator\AppData\Local\local.aiStudio.yoko\stable\app\Resources\app\bun\index.js'
$t=[System.IO.File]::ReadAllText($f)
$start = $t.IndexOf('{number:"001"')
$eb = $t.LastIndexOf('entries:[', $start)
$end = $t.IndexOf('}],metadataSource:', $start)
$json = $t.Substring($eb + 8, $end - ($eb+8) + 1)
$out = 'C:\AI\Ai_Agent\AI自媒体赛道\output\reports\_directors_dataset.json'
[System.IO.File]::WriteAllText($out, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Output "WROTE $out len=$($json.Length)"

$j = $json | ConvertFrom-Json
Write-Output "PARSED entries=$($j.Count)"

$rep = 'C:\AI\Ai_Agent\AI自媒体赛道\output\reports\_directors_summary.txt'
$sb = New-Object System.Text.StringBuilder
function W($s){ [void]$sb.AppendLine($s) }
W "ENTRIES=$($j.Count)"
W ""
W "=== FIELD NAMES ==="
$fields=@{}
foreach($e in $j){ foreach($p in $e.PSObject.Properties.Name){ $fields[$p]=($fields[$p]+1) } }
$fields.GetEnumerator()|Sort-Object Name|%{ W "  $($_.Key): $($_.Value)" }
W ""
W "=== CATEGORIES ==="
$j | Group-Object category | ForEach-Object { W ("{0,-24} {1}" -f $_.Name,$_.Count) }
W ""
W "=== personRole ==="
$j | Group-Object personRole | ForEach-Object { W ("{0,-12} {1}" -f $_.Name,$_.Count) }
W ""
W "=== entries WITH portrait vs WITHOUT ==="
$withP = @($j | Where-Object { $_.portrait -and $_.portrait -ne '' })
$noP   = @($j | Where-Object { -not $_.portrait -or $_.portrait -eq '' })
W "withPortrait=$($withP.Count) withoutPortrait=$($noP.Count)"
W "numbers WITHOUT portrait: $(($noP | ForEach-Object { $_.number }) -join ', ')"
W ""
W "=== colors count distribution ==="
$j | Group-Object { $_.colors.Count } | ForEach-Object { W "  $($_.Name) colors: $($_.Count) entries" }
W ""
W "=== 5 SAMPLE ENTRIES (full) ==="
foreach($n in @('001','002','057','100','144','165','200')){
  $e = $j | Where-Object { $_.number -eq $n }
  if($e){
    W "---- #$($e.number) ----"
    W "  name: $($e.name)"
    W "  english: $($e.english)"
    W "  indexName: $($e.indexName)"
    W "  category: $($e.category)"
    W "  summary: $($e.summary)"
    W "  portrait: $($e.portrait)"
    W "  portraitSource: $($e.portraitSource.entry) sha256=$($e.portraitSource.sha256)"
    W "  colors ($($e.colors.Count)): " + (($e.colors | ForEach-Object { "$($_.hex) $($_.name)" }) -join ' | ')
    W "  sourceSnapshot.doc=$($e.sourceSnapshot.documentSha256)"
    W "  sourceSnapshot.palette=$($e.sourceSnapshot.paletteSha256)"
    W "  personRole: $($e.personRole) / $($e.roleLabel)"
    W ""
  }
}
W "=== ALL ENTRIES compact table ==="
foreach($e in $j){
  W ("{0}`t{1}`t{2}`t{3}`t{4}`t{5}" -f $e.number,$e.name,$e.english,$e.category,$e.personRole,(($e.colors|%{$_.hex}) -join ','))
}
[System.IO.File]::WriteAllText($rep, $sb.ToString(), (New-Object System.Text.UTF8Encoding($false)))
Write-Output "WROTE $rep"
