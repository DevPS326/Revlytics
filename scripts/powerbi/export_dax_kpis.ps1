# Revlytics — export the dashboard KPIs from the Power BI model for reconciliation.
#
# Prerequisite: dashboard/Revlytics.pbip (or powerbi.pbix) is open in Power BI Desktop
# and refreshed. The script connects to Desktop's local Analysis Services engine
# (localhost only, no credentials), evaluates kpi_checks.dax and writes
# docs/validation/kpis_dax.csv, which src/validate_kpis.py picks up.
#
#   powershell -ExecutionPolicy Bypass -File scripts/powerbi/export_dax_kpis.ps1
#   python src/validate_kpis.py --sql

param(
    [string]$PowerBIBin = "C:\Program Files\Microsoft Power BI Desktop\bin"
)
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")

# ADOMD.NET client shipped with Power BI Desktop (the loader warning for unused types is harmless)
try { Add-Type -Path (Join-Path $PowerBIBin "Microsoft.PowerBI.AdomdClient.dll") } catch { }

# Port of the local engine: written by Desktop to msmdsrv.port.txt (MSI and Store installs)
$portFiles = @(
    Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Power BI Desktop\AnalysisServicesWorkspaces\*\Data\msmdsrv.port.txt" -ErrorAction SilentlyContinue
    Get-ChildItem "$env:USERPROFILE\Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces\*\Data\msmdsrv.port.txt" -ErrorAction SilentlyContinue
) | Sort-Object LastWriteTime -Descending
if (-not $portFiles) { throw "Power BI Desktop is not running with a model open." }
$port = ([IO.File]::ReadAllText($portFiles[0].FullName, [Text.Encoding]::Unicode)).Trim()

$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$port")
$conn.Open()
$cmd = $conn.CreateCommand()
$cmd.CommandText = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "kpi_checks.dax"))
$cmd.CommandTimeout = 300
$reader = $cmd.ExecuteReader()
$rows = @("kpi,value")
while ($reader.Read()) {
    $value = $reader.GetValue(1)
    $text = if ($null -eq $value -or $value -is [DBNull]) { "" } else { ([double]$value).ToString("R", [Globalization.CultureInfo]::InvariantCulture) }
    $rows += "$($reader.GetValue(0)),$text"
}
$reader.Close(); $conn.Close()

$out = Join-Path $repo "docs\validation\kpis_dax.csv"
New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
[IO.File]::WriteAllLines($out, $rows)
Write-Output "Exported $($rows.Count - 1) KPIs from localhost:$port -> $out"
