# Revlytics — fresh DAX execution, end to end.
#
# Opens dashboard/Revlytics.pbip in Power BI Desktop, waits for Desktop's local
# Analysis Services engine, runs a full TMSL refresh of the model from this
# checkout's data/powerbi/ CSVs, checks the fact row count, and then exports the
# 38 KPI measures with export_dax_kpis.ps1 (docs/validation/kpis_dax.csv).
#
#   powershell -ExecutionPolicy Bypass -File scripts/powerbi/refresh_and_export_dax.ps1
#   python src/validate_kpis.py --sql
#
# The DataFolder parameter is pointed at this checkout for the run and reset to the
# placeholder afterwards. The Desktop instance this script started is closed without
# saving, so no project file is rewritten. Localhost only; no credentials.

param(
    [string]$PowerBIBin = "C:\Program Files\Microsoft Power BI Desktop\bin"
)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
try { Add-Type -Path (Join-Path $PowerBIBin "Microsoft.PowerBI.AdomdClient.dll") } catch { }  # loader warning for unused types is harmless

function Write-Step([string]$text) { "[$((Get-Date).ToString('HH:mm:ss'))] $text" }

& python (Join-Path $repo "scripts\powerbi\set_data_folder.py")
if ($LASTEXITCODE -ne 0) { throw "set_data_folder.py failed" }
$started = Get-Date
$desktop = $null
try {
    $desktop = Start-Process -FilePath (Join-Path $PowerBIBin "PBIDesktop.exe") -PassThru `
        -ArgumentList ('"' + (Join-Path $repo "dashboard\Revlytics.pbip") + '"')
    Write-Step "Power BI Desktop started (pid $($desktop.Id))"

    # Desktop writes the engine port to msmdsrv.port.txt (MSI and Store installs).
    $port = $null
    for ($i = 0; $i -lt 90 -and -not $port; $i++) {
        Start-Sleep -Seconds 2
        $file = @(
            Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop\AnalysisServicesWorkspaces\*\Data\msmdsrv.port.txt" -ErrorAction SilentlyContinue
            Get-ChildItem "$env:USERPROFILE\Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces\*\Data\msmdsrv.port.txt" -ErrorAction SilentlyContinue
        ) | Where-Object { $_.LastWriteTime -gt $started } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($file) { $port = ([IO.File]::ReadAllText($file.FullName, [Text.Encoding]::Unicode)).Trim() -replace '[^\d]', '' }
    }
    if (-not $port) { throw "No local Analysis Services engine appeared within 180 s" }
    Write-Step "engine port $port"

    $conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$port")
    $database = $null
    for ($i = 0; $i -lt 60 -and -not $database; $i++) {
        try {
            $conn.Open()
            $catalogs = $conn.GetSchemaDataSet("DBSCHEMA_CATALOGS", $null).Tables[0].Rows
            if ($catalogs.Count -gt 0) { $database = $catalogs[0]["CATALOG_NAME"] }
            $conn.Close()
        } catch { }
        if (-not $database) { Start-Sleep -Seconds 2 }
    }
    if (-not $database) { throw "The model database did not load" }
    Write-Step "model loaded; running a full refresh"

    $conn.ConnectionString = "Data Source=localhost:$port;Initial Catalog=$database"
    $conn.Open()
    $refresh = $conn.CreateCommand()
    $refresh.CommandText = '{"refresh":{"type":"full","objects":[{"database":"' + $database + '"}]}}'
    $refresh.CommandTimeout = 900
    $null = $refresh.ExecuteNonQuery()
    $count = $conn.CreateCommand()
    $count.CommandText = 'EVALUATE ROW("rows", COUNTROWS(fact_orders))'
    $reader = $count.ExecuteReader(); $null = $reader.Read()
    Write-Step "refreshed: fact_orders rows = $($reader.GetValue(0))"
    $reader.Close(); $conn.Close()

    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "export_dax_kpis.ps1") -PowerBIBin $PowerBIBin
    if ($LASTEXITCODE -ne 0) { throw "export_dax_kpis.ps1 failed" }
    Write-Step "export finished"
}
finally {
    if ($desktop) { Stop-Process -Id $desktop.Id -Force -ErrorAction SilentlyContinue }
    Get-Process msmdsrv -ErrorAction SilentlyContinue | Where-Object { $_.StartTime -ge $started } |
        Stop-Process -Force -ErrorAction SilentlyContinue
    & python (Join-Path $repo "scripts\powerbi\set_data_folder.py") --reset
}
