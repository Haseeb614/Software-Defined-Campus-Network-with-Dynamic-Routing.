# Build project artifacts from local project sources and measurements.
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Out = Join-Path $Root 'docs\final_report'
New-Item -ItemType Directory -Force -Path $Out | Out-Null

function XmlEscape([string]$Value) {
    return [System.Security.SecurityElement]::Escape($Value)
}

function New-MinimalDocx([string]$Path, [string]$Title, [hashtable[]]$Sections) {
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('sdn-docx-' + [guid]::NewGuid())
    New-Item -ItemType Directory -Force -Path (Join-Path $tmp '_rels'),(Join-Path $tmp 'word'),(Join-Path $tmp 'word\_rels'),(Join-Path $tmp 'docProps') | Out-Null
    $body = '<w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>' + (XmlEscape $Title) + '</w:t></w:r></w:p>'
    foreach ($section in $Sections) {
        $body += '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>' + (XmlEscape $section.Heading) + '</w:t></w:r></w:p>'
        foreach ($paragraph in ($section.Body -split "`n")) {
            if ($paragraph.Trim()) { $body += '<w:p><w:r><w:t xml:space="preserve">' + (XmlEscape $paragraph.Trim()) + '</w:t></w:r></w:p>' }
        }
    }
    $doc = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + $body + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1000" w:right="1000" w:bottom="1000" w:left="1000"/></w:sectPr></w:body></w:document>'
    $content = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>'
    $rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>'
    $core = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>' + (XmlEscape $Title) + '</dc:title><dc:creator>SDN Campus Network</dc:creator></cp:coreProperties>'
    Set-Content -LiteralPath (Join-Path $tmp '[Content_Types].xml') -Value $content -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $tmp '_rels\.rels') -Value $rels -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $tmp 'word\document.xml') -Value $doc -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $tmp 'docProps\core.xml') -Value $core -Encoding UTF8
    $zip = "$Path.zip"; if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path (Join-Path $tmp '*') -DestinationPath $zip -Force
    Move-Item -LiteralPath $zip -Destination $Path -Force
    Remove-Item -LiteralPath $tmp -Recurse -Force
}

function New-SummaryPdf([string]$Path, [string]$Title, [string[]]$Lines) {
    $text = @('SDN Campus Network', $Title) + $Lines
    $stream = "BT`n/F1 14 Tf`n50 760 Td`n"
    $first = $true
    foreach ($line in $text) {
        if (-not $first) { $stream += '0 -20 Td' + "`n" }; $first = $false
        $safe = ($line -replace '\\','\\' -replace '\(','\(' -replace '\)','\)')
        $stream += "($safe) Tj`n"
    }
    $stream += 'ET'
    $objects = @(
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        "<< /Length $([Text.Encoding]::ASCII.GetByteCount($stream)) >>`nstream`n$stream`nendstream",
        '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
    )
    $pdf = '%PDF-1.4`n'; $offsets = @(0)
    for ($i=0; $i -lt $objects.Count; $i++) { $offsets += [Text.Encoding]::ASCII.GetByteCount($pdf); $pdf += "${i+1} 0 obj`n$($objects[$i])`nendobj`n" }
    $xref = [Text.Encoding]::ASCII.GetByteCount($pdf); $pdf += "xref`n0 $($objects.Count+1)`n0000000000 65535 f `n"; for ($i=1; $i -lt $offsets.Count; $i++) { $pdf += ('{0:D10} 00000 n ' -f $offsets[$i]) + "`n" }; $pdf += "trailer`n<< /Size $($objects.Count+1) /Root 1 0 R >>`nstartxref`n$xref`n%%EOF`n"
    [IO.File]::WriteAllBytes($Path, [Text.Encoding]::ASCII.GetBytes($pdf))
}

function New-MinimalPptx([string]$Path, [string[]]$Titles) {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('sdn-pptx-' + [guid]::NewGuid())
    $dirs = @('_rels','ppt','ppt\_rels','ppt\slides','ppt\slides\_rels','ppt\slideLayouts','ppt\slideLayouts\_rels','ppt\slideMasters','ppt\slideMasters\_rels','ppt\theme')
    foreach ($dir in $dirs) { New-Item -ItemType Directory -Force -Path (Join-Path $tmp $dir) | Out-Null }
    $ct = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
    for ($i=1; $i -le $Titles.Count; $i++) { $ct += '<Override PartName="/ppt/slides/slide' + $i + '.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' }
    $ct += '</Types>'
    $rootRel = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>'
    $sldIds = ''; for ($i=1; $i -le $Titles.Count; $i++) { $sldIds += '<p:sldId id="' + (255 + $i) + '" r:id="rId' + $i + '"/>' }
    $pres = '<?xml version="1.0" encoding="UTF-8"?><p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldIdLst>' + $sldIds + '</p:sldIdLst><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rIdMaster"/></p:sldMasterIdLst><p:slideSize cx="12192000" cy="6858000"/><p:notesSize cx="6858000" cy="9144000"/></p:presentation>'
    $presRels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    for ($i=1; $i -le $Titles.Count; $i++) { $presRels += '<Relationship Id="rId' + $i + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide' + $i + '.xml"/>' }
    $presRels += '<Relationship Id="rIdMaster" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/></Relationships>'
    $master = '<?xml version="1.0" encoding="UTF-8"?><p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld><p:sldLayoutIdLst><p:sldLayoutId id="1" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles/></p:sldMaster>'
    $masterRels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>'
    $layout = '<?xml version="1.0" encoding="UTF-8"?><p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="title"><p:cSld name="Title Slide"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
    $layoutRels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>'
    $theme = '<?xml version="1.0" encoding="UTF-8"?><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="SDN"><a:themeElements><a:clrScheme name="SDN"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="182A49"/></a:dk2><a:lt2><a:srgbClr val="F5F7FB"/></a:lt2><a:accent1><a:srgbClr val="3569B8"/></a:accent1><a:accent2><a:srgbClr val="37A66D"/></a:accent2><a:accent3><a:srgbClr val="E78C18"/></a:accent3><a:accent4><a:srgbClr val="C52828"/></a:accent4><a:accent5><a:srgbClr val="546174"/></a:accent5><a:accent6><a:srgbClr val="FFFFFF"/></a:accent6><a:hlink><a:srgbClr val="3569B8"/></a:hlink><a:folHlink><a:srgbClr val="C52828"/></a:folHlink></a:clrScheme><a:fontScheme name="SDN"><a:majorFont><a:latin typeface="Aptos Display"/></a:majorFont><a:minorFont><a:latin typeface="Aptos"/></a:minorFont></a:fontScheme><a:fmtScheme name="SDN"><a:fillStyleLst/><a:lnStyleLst/><a:effectStyleLst/><a:bgFillStyleLst/></a:fmtScheme></a:themeElements></a:theme>'
    Set-Content -LiteralPath (Join-Path $tmp '[Content_Types].xml') -Value $ct -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp '_rels\.rels') -Value $rootRel -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\presentation.xml') -Value $pres -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\_rels\presentation.xml.rels') -Value $presRels -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\slideMasters\slideMaster1.xml') -Value $master -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\slideMasters\_rels\slideMaster1.xml.rels') -Value $masterRels -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\slideLayouts\slideLayout1.xml') -Value $layout -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\slideLayouts\_rels\slideLayout1.xml.rels') -Value $layoutRels -Encoding UTF8; Set-Content -LiteralPath (Join-Path $tmp 'ppt\theme\theme1.xml') -Value $theme -Encoding UTF8
    for ($i=1; $i -le $Titles.Count; $i++) {
        $title = XmlEscape $Titles[$i-1]
        $slide = '<?xml version="1.0" encoding="UTF-8"?><p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/><p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="3200"/><a:t>' + $title + '</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
        Set-Content -LiteralPath (Join-Path $tmp "ppt\slides\slide$i.xml") -Value $slide -Encoding UTF8
        Set-Content -LiteralPath (Join-Path $tmp "ppt\slides\_rels\slide$i.xml.rels") -Value '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>' -Encoding UTF8
    }
    $zip = "$Path.zip"; if (Test-Path $zip) { Remove-Item $zip -Force }; Compress-Archive -Path (Join-Path $tmp '*') -DestinationPath $zip -Force; Move-Item $zip $Path -Force; Remove-Item $tmp -Recurse -Force
}

function New-ArchitectureSvg([string]$Path, [string]$Title, [string[]]$Boxes) {
    $svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420"><rect width="100%" height="100%" fill="#f5f7fb"/><text x="40" y="55" font-family="Arial" font-size="28" font-weight="bold" fill="#182a49">' + (XmlEscape $Title) + '</text>'
    $x = 40; $y = 120
    foreach ($box in $Boxes) { $svg += '<rect x="' + $x + '" y="' + $y + '" width="250" height="90" rx="12" fill="#ffffff" stroke="#3569b8" stroke-width="3"/><text x="' + ($x+125) + '" y="' + ($y+52) + '" text-anchor="middle" font-family="Arial" font-size="18" fill="#172033">' + (XmlEscape $box) + '</text>'; $x += 300; if ($x -gt 740) { $x = 40; $y += 130 } }
    Set-Content -LiteralPath $Path -Value ($svg + '</svg>') -Encoding UTF8
}

$phase2 = Get-Content (Join-Path $Root 'results\phase2-validation.json') -Raw
$phase3 = Get-Content (Join-Path $Root 'results\phase3-validation.json') -Raw
$phase4 = Get-Content (Join-Path $Root 'results\phase4-dynamic-validation.json') -Raw
$cong = Get-Content (Join-Path $Root 'results\congestion-experiment.json') -Raw
$common = @(
    @{Heading='Abstract'; Body='This project implements a configuration-driven software-defined campus network with 15 hosts, 8 Open vSwitch switches, centralized OS-Ken control, baseline routing, dynamic routing, directional telemetry, failure recovery, and a dependency-free dashboard.'},
    @{Heading='Measured evidence'; Body="Phase 2 topology evidence: $phase2`nPhase 3 baseline evidence: $phase3`nPhase 4 dynamic failure-recovery evidence: $phase4`nCongestion evidence: $cong"},
    @{Heading='Limitations'; Body='The controlled iPerf run transmitted approximately 44.5 Mbps and cleaned up correctly, but OpenFlow-reported utilization remained near zero. Congestion-driven rerouting is therefore not claimed as verified. The project records passed:false and documents the measurement gap.'},
    @{Heading='Conclusion'; Body='The topology, controller, baseline routing, dynamic failure recovery, telemetry primitives, dashboard, tests, and one-click operation are implemented. Further work should reconcile OVS counters with the iPerf path before claiming congestion rerouting.'}
)
$reports = @{
    'Final_Project_Report' = @($common + @(@{Heading='System and implementation'; Body='The controller maintains a live directed graph from OpenFlow and LLDP events. Routes are installed as owned OpenFlow rules. Dynamic cost combines hop, delay, bandwidth, and utilization terms.'}))
    'System_Architecture' = @(@{Heading='Architecture'; Body='Windows launches an Ubuntu VirtualBox VM. The guest runs Mininet and Open vSwitch. OS-Ken speaks OpenFlow 1.3, collects discovery and port statistics, computes routes, installs rules, and publishes runtime-state.json. The dashboard polls that state over HTTP.'},$common[2])
    'Technologies_Used' = @(@{Heading='Technologies'; Body='Python, OS-Ken, OpenFlow 1.3, Mininet, Open vSwitch, NetworkX, PyYAML, Ubuntu, VirtualBox, iPerf3, tcpdump/TShark-compatible tooling, HTML/CSS/JavaScript, PowerShell, Bash, and Git are used by the repository.'},$common[2])
    'Testing_and_Validation_Report' = @(@{Heading='Test cases'; Body='Automated unit tests cover topology validation, routing, utilization, congestion state, dashboard HTTP output, and traffic cleanup. Practical evidence covers exact topology counts, OpenFlow 1.3, host-pair connectivity, bounded flow installation, and failure recovery.'},@{Heading='Status'; Body='Passed: topology, baseline routing, dynamic failure recovery, dashboard endpoint, and cleanup tests. Unresolved: congestion-driven rerouting because measured iPerf and controller telemetry disagree.'},$common[2])
}
foreach ($name in $reports.Keys) {
    New-MinimalDocx (Join-Path $Out "$name.docx") $name $reports[$name]
    New-SummaryPdf (Join-Path $Out "$name.pdf") $name @('Generated from repository evidence.', 'See the matching DOCX and docs/HANDOFF.md for details.', 'Congestion rerouting is unresolved and is not marked passed.')
}

$slides = @('Title and team placeholders','Problem statement','Project objectives','What is SDN?','Proposed architecture','Network topology','Technologies used','Baseline routing','Dynamic routing','Congestion detection status','Failure recovery','Dashboard demonstration','Experimental results','Limitations and future work','Conclusion')
$html = '<!doctype html><meta charset="utf-8"><title>SDN Campus Network Presentation</title><style>body{font:24px system-ui;margin:0;background:#182a49;color:#fff}.slide{box-sizing:border-box;width:100vw;height:100vh;padding:8vw;page-break-after:always}h1{font-size:48px}li{margin:18px}</style>'
foreach ($slide in $slides) { $html += '<section class="slide"><h1>' + (XmlEscape $slide) + '</h1><ul><li>SDN Campus Network with Dynamic Routing</li><li>Editable placeholder: student names, registration numbers, instructor, university</li><li>Use measured JSON evidence; congestion status is unresolved unless passed=true.</li></ul></section>' }
Set-Content -LiteralPath (Join-Path $Out 'SDN_Project_Presentation.html') -Value $html -Encoding UTF8
New-MinimalPptx (Join-Path $Out 'SDN_Project_Presentation.pptx') $slides
$arch = Join-Path $Root 'docs\architecture'
New-ArchitectureSvg (Join-Path $arch 'overall-system.svg') 'Overall system architecture' @('Windows launcher','Ubuntu VM + Mininet','OS-Ken controller','Dashboard')
New-ArchitectureSvg (Join-Path $arch 'topology.svg') 'Campus topology' @('8 switches','15 hosts','28 links','OpenFlow 1.3')
New-ArchitectureSvg (Join-Path $arch 'controller-internal.svg') 'Controller internal architecture' @('Discovery','Operational graph','Routing policy','Flow manager')
New-ArchitectureSvg (Join-Path $arch 'packet-forwarding.svg') 'Packet forwarding workflow' @('PacketIn','Learn host','Compute path','Install rules')
New-ArchitectureSvg (Join-Path $arch 'baseline-routing.svg') 'Baseline routing workflow' @('Graph','Fixed hop cost','Shortest path','Flow rules')
New-ArchitectureSvg (Join-Path $arch 'dynamic-routing.svg') 'Dynamic routing workflow' @('Counters','EWMA utilization','Dynamic cost','Alternative path')
New-ArchitectureSvg (Join-Path $arch 'congestion-reroute.svg') 'Congestion detection and rerouting' @('Port counters','Threshold state','Recompute path','Install rules')
New-ArchitectureSvg (Join-Path $arch 'failure-recovery.svg') 'Link failure and recovery' @('Link down','Remove edge','Recalculate','Continue traffic')
New-ArchitectureSvg (Join-Path $arch 'demonstration-workflow.svg') 'Demonstration workflow' @('RUN_SDN_PROJECT.bat','Dashboard','Policy demo','STOP_SDN_PROJECT.bat')
Write-Host "Generated reports in $Out" -ForegroundColor Green
