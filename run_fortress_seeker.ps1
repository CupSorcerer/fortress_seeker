param(
    [switch]$GUI,
    [string]$Version = "1.21",
    [string]$Seed = "20241029",
    [int]$OriginX = 0,
    [int]$OriginZ = 0,
    [string]$TargetBiome = "soul_sand_valley",
    [int]$SearchRadius = 5000,
    [int]$MinArea = 62500,
    [int]$MinSide = 0,
    [int]$RequiredIntersections = 2,
    [string]$IntersectionShape = "2x2",
    [switch]$Simulate,
    [string]$RegionDir = "nether_region_copy",
    [string]$FinderCmd = "java -jar structure-finder.jar"
)

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$py = Join-Path $scriptDir "fortress_seeker.py"

if ($GUI) {
    # ── 启动图形界面 ──
    Write-Host "启动图形界面..."
    python (Join-Path $scriptDir "fortress_gui.py")
    return
}

# ── CLI 模式 ──
Write-Host "=== 下界要塞寻找器 ==="
Write-Host "Version=$Version Seed=$Seed Origin=($OriginX,$OriginZ) Biome=$TargetBiome"
Write-Host "MinArea=$MinArea MinSide=$MinSide Intersections=$RequiredIntersections Shape=$IntersectionShape"
if ($Simulate) { Write-Host "Mode: SIMULATE" } else { Write-Host "RegionDir: $RegionDir" }

$cmd = "python `"$py`" --version $Version --seed $Seed --origin-x $OriginX --origin-z $OriginZ --target-biome $TargetBiome --min-area $MinArea --min-side $MinSide --required-intersections $RequiredIntersections --intersection-shape $IntersectionShape"
if ($Simulate) { 
    $cmd += " --simulate" 
} else {
    $cmd += " --region-dir `"$RegionDir`""
}

Write-Host "Executing: $cmd"
Write-Host "====================="
iex $cmd
