param([Parameter(Mandatory=$true)][string]$Run)
$ErrorActionPreference = 'Stop'
$folder = (Resolve-Path -LiteralPath $Run).Path
$preview = Join-Path $folder 'preview'
New-Item -ItemType Directory -Path $preview | Out-Null
$items = Get-ChildItem -LiteralPath (Join-Path $folder 'decks') -Filter '*.pptx' -File | Where-Object { $_.BaseName -match '-(classic|paper|blue)$' }
$items += Get-Item -LiteralPath (Join-Path $folder 'S3-before-normalization.pptx')
$app = New-Object -ComObject PowerPoint.Application
$summary = @()
try {
    foreach ($item in $items) {
        $target = Join-Path $preview $item.BaseName
        New-Item -ItemType Directory -Path $target | Out-Null
        $ppt = $null
        try {
            $watch = [System.Diagnostics.Stopwatch]::StartNew()
            $ppt = $app.Presentations.Open($item.FullName, -1, 0, 0)
            $pages = $ppt.Slides.Count
            for ($i = 1; $i -le $pages; $i++) {
                $ppt.Slides.Item($i).Export((Join-Path $target ('{0:00}.png' -f $i)), 'PNG', 1280, 720)
            }
            $watch.Stop()
            $high = @()
            $boxes = 0
            foreach ($slide in $ppt.Slides) {
                foreach ($shape in $slide.Shapes) {
                    if ($shape.HasTextFrame -and $shape.TextFrame.HasText) {
                        $boxes++
                        $delta = $shape.TextFrame.TextRange.BoundHeight - $shape.Height
                        if ($delta -gt 2) {
                            $high += [pscustomobject]@{page=$slide.SlideIndex;id=$shape.Id;excess_pt=[Math]::Round($delta,2)}
                        }
                    }
                }
            }
            $summary += [pscustomobject]@{name=$item.BaseName;version=$app.Version;pages=$pages;export_ms=$watch.ElapsedMilliseconds;boxes=$boxes;high=$high}
            $summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $folder 'preview.json') -Encoding utf8
            Write-Output "$($item.BaseName) $pages pages, $boxes text boxes, $($high.Count) warnings."
        } finally {
            if ($ppt) { $ppt.Close() }
        }
    }
} finally {
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
