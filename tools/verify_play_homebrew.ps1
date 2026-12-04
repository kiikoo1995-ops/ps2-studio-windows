param(
  [ValidateSet('cubes_demo','console_demo')][string]$Demo = 'cubes_demo',
  [ValidatePattern('^[a-z0-9_-]+$')][string]$CaseName = '',
  [string]$EnginePath = 'engine/play/Play.exe',
  [string]$LauncherPath,
  [switch]$Native,
  [switch]$RequireAppLocalRuntime,
  [ValidateSet(1,2,4,8)][int]$Scale = 1,
  [ValidateRange(15,600)][int]$DurationSeconds = 35
)
$ErrorActionPreference = 'Stop'

# A freely licensed homebrew PS2 demo (MIT). Never packaged with PS2 Studio.
$sourceCommit = '602441a6877a3136709d6320664340d52e3027a1'
$sourceBlob = if ($Demo -eq 'cubes_demo') { '27373da3d4fdf547d12910b6eb66db56598d0308' } else { 'fb916d10e7c6a1ce19c04dd86c8a8ad2ecd441ae' }
$expectedSize = if ($Demo -eq 'cubes_demo') { 243288 } else { 233856 }
if (!$CaseName) { $CaseName = $Demo }
$casePath = Join-Path 'homebrew-test' $CaseName
if (Test-Path -LiteralPath $casePath) { throw 'Refusing to reuse stale test evidence' }
New-Item -ItemType Directory -Force $casePath | Out-Null
$folder = (Resolve-Path -LiteralPath $casePath).Path
$elf = Join-Path $folder "$Demo.elf"
$url = "https://raw.githubusercontent.com/glampert/ps2-homebrew/$sourceCommit/source/demos/bin/$Demo.elf"
Invoke-WebRequest -Uri $url -OutFile $elf
if ((Get-Item $elf).Length -ne $expectedSize) { throw 'Unexpected homebrew ELF size' }
$blob = (& git hash-object $elf).Trim()
if ($LASTEXITCODE -ne 0 -or $blob -ne $sourceBlob) { throw "Unexpected homebrew ELF: $blob" }
$header = [System.IO.File]::ReadAllBytes($elf)
if ($header[0] -ne 127 -or $header[1] -ne 69 -or $header[2] -ne 76 -or $header[3] -ne 70) {
  throw 'Homebrew file is not ELF'
}

$exe = (Resolve-Path -LiteralPath $EnginePath).Path
$dir = Split-Path $exe
$localMesa = Join-Path $dir 'opengl32.dll'
$localIcd = Join-Path $dir 'libgallium_wgl.dll'
if ($Native) {
  if ((Test-Path -LiteralPath $localMesa) -or (Test-Path -LiteralPath $localIcd)) {
    throw 'Native test must not load a locally staged Mesa driver'
  }
} elseif (!(Test-Path -LiteralPath $localMesa) -or !(Test-Path -LiteralPath $localIcd)) {
  throw 'Pinned app-local Mesa is required for Windows software tests'
}
$env:QT_OPENGL = 'desktop'
$env:PS2STUDIO_RENDERER = 'opengl'
$env:PS2STUDIO_RESOLUTION = [string]$Scale
$marker = Join-Path $folder 'elf-boot-confirmed.txt'
$statsFile = Join-Path $folder 'guest-stats.tsv'
$env:PS2STUDIO_CI_ELF_MARKER = $marker
$framePath = Join-Path $folder 'guest-frame.bmp'
$env:PS2STUDIO_CI_FRAME_PATH = $framePath
$env:PS2STUDIO_CI_STATS_FILE = $statsFile
$portable = Join-Path $dir 'portable.txt'
$portableData = Join-Path $dir 'Play Data Files'
if ((Test-Path -LiteralPath $portable) -or (Test-Path -LiteralPath $portableData)) {
  throw 'Use an isolated engine directory: existing portable data will not be modified'
}
New-Item -ItemType File -Path $portable | Out-Null
$proc = $null
try {
  $start = [System.Diagnostics.ProcessStartInfo]::new()
  $start.UseShellExecute = $false
  if ($LauncherPath) {
    $start.FileName = (Resolve-Path -LiteralPath $LauncherPath).Path
    $start.WorkingDirectory = Split-Path $start.FileName
    $profile = @{1='auto'; 2='balanced'; 4='quality'; 8='ultra'}[$Scale]
    $arguments = @('--boot', $elf, '--profile', $profile)
    if (!$Native) { $arguments += '--mesa' }
  } else {
    $start.FileName = $exe
    $start.WorkingDirectory = $dir
    $arguments = @('--elf', $elf)
  }
  foreach ($argument in $arguments) { $start.ArgumentList.Add($argument) }
  $proc = [System.Diagnostics.Process]::Start($start)
  Start-Sleep -Seconds $DurationSeconds
  $proc.Refresh()
  if ($proc.HasExited) { throw "Launcher terminated during homebrew: $($proc.ExitCode)" }
  $engine = $proc
  if ($LauncherPath) {
    $matchingEngines = @(Get-Process -Name Play -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe })
    if ($matchingEngines.Count -ne 1) { throw 'Packaged launcher did not start its exact bundled Play! executable' }
    $engine = $matchingEngines[0]
  }
  if ($engine.MainWindowHandle -eq 0 -or !$engine.Responding) { throw 'Play window not responsive' }
  $modules = @($engine.Modules)
  if ($RequireAppLocalRuntime) {
    foreach ($dll in @('msvcp140.dll','msvcp140_1.dll','vcruntime140.dll','vcruntime140_1.dll')) {
      $expectedPath = Join-Path $dir $dll
      if (!($modules | Where-Object { $_.FileName -eq $expectedPath })) {
        throw "App-local VC runtime was not loaded from the packaged engine: $dll"
      }
    }
    Write-Host 'PACKAGED_APP_LOCAL_MSVC_PASS: all four runtime modules loaded from bundled Play!'
  }
  if ($Native) {
    $systemGl = Join-Path $env:SystemRoot 'System32/opengl32.dll'
    if (!($modules | Where-Object { $_.FileName -eq $systemGl })) { throw 'Native OpenGL loader not loaded' }
    if ($modules | Where-Object { $_.ModuleName -in @('opengl32sw.dll', 'libgallium_wgl.dll') }) {
      throw 'Native OpenGL test selected software graphics instead'
    }
  } else {
    foreach ($modulePath in @($localMesa, $localIcd)) {
      if (!($modules | Where-Object { $_.FileName -eq $modulePath })) {
        throw "Expected pinned software module was not loaded: $modulePath"
      }
    }
  }
  if (!(Test-Path $marker)) { throw 'ELF_BOOT_MARKER_MISSING: BootElf did not finish' }
  if ((Get-Content $marker -Raw).Trim() -ne 'BOOT_ELF_LOADED_AND_VM_RESUMED') {
    throw 'Unexpected ELF boot marker'
  }
  Write-Host 'HOMEBREW_ELF_BOOT_PASS: Play core loaded the original ELF and resumed VM'
  if (!(Test-Path $statsFile)) { throw 'GUEST_FPS_MISSING: no frame counters exported' }
  $samples = @()
  foreach ($line in @(Get-Content $statsFile)) {
    if ($line -match '^([0-9]+)\t([0-9]+)$') {
      $samples += [int]$Matches[1]
    }
  }
  $positive = @($samples | Where-Object { $_ -gt 0 })
  if ($positive.Count -lt 3) {
    throw "GUEST_FPS_ZERO_OR_STALLED: positive=$($positive.Count), all=$($samples.Count)"
  }
  $avgFps = [math]::Round(($positive | Measure-Object -Average).Average, 1)
  $minFps = ($positive | Measure-Object -Minimum).Minimum
  $maxFps = ($positive | Measure-Object -Maximum).Maximum
  $allAvg = [math]::Round(($samples | Measure-Object -Average).Average, 1)
  $zeroSamples = @($samples | Where-Object { $_ -eq 0 }).Count
  Write-Host "GUEST_FPS_MEASURED: positive_average=$avgFps positive_min=$minFps max=$maxFps all_average=$allAvg zero_samples=$zeroSamples total_samples=$($samples.Count) (emulator frame counter)"
  $frameLog = $framePath + '.log'
  if (Test-Path $frameLog) { Get-Content -LiteralPath $frameLog | Select-Object -Last 20 | ForEach-Object { Write-Host $_ } }
  else { Write-Warning 'No GS presentation hook log: VM ticks alone do not establish rendered frames.' }
  $flipLog = $framePath + '.flips.tsv'
  if (!(Test-Path -LiteralPath $flipLog)) { throw 'GS presentation timings are missing' }
  $elapsed = [System.Collections.Generic.List[double]]::new()
  foreach ($line in Get-Content -LiteralPath $flipLog) {
    if ($line -match '^([0-9]+)\t1\t([0-9]+)$') {
      if ([int]$Matches[2] -ne $Scale) { throw "Effective internal scale differs from requested $($Scale)x" }
      if ([double]$Matches[1] -ge 2000000) { $elapsed.Add([double]$Matches[1]) }
    }
  }
  if ($elapsed.Count -lt 31) { throw 'Insufficient GS presentation samples after startup' }
  $deltas = for ($i = 1; $i -lt $elapsed.Count; $i++) {
    if ($elapsed[$i] -gt $elapsed[$i-1]) { ($elapsed[$i] - $elapsed[$i-1]) / 1000 }
  }
  $sorted = @($deltas | Sort-Object)
  if ($sorted.Count -lt 30) { throw 'Insufficient positive GS timing intervals' }
  $p95 = $sorted[[int][math]::Ceiling(0.95 * $sorted.Count) - 1]
  $p99 = $sorted[[int][math]::Ceiling(0.99 * $sorted.Count) - 1]
  $tail = [math]::Max(1, [int][math]::Ceiling(0.01 * $sorted.Count))
  $tailMean = ($sorted | Select-Object -Last $tail | Measure-Object -Average).Average
  Write-Host ("GS_TIMING_MEASURED: scale={0}x intervals={1} p95_ms={2:F2} p99_ms={3:F2} one_percent_low={4:F1} (GS presentation intervals after first 2s)" -f $Scale,$sorted.Count,$p95,$p99,(1000/$tailMean))
  if (!(Test-Path $framePath)) { throw 'GUEST_FRAME_MISSING: no pre-swap OpenGL framebuffer capture' }
  Add-Type -AssemblyName System.Drawing
  $bitmap = [System.Drawing.Bitmap]::new($framePath)
  try {
    if ($bitmap.Width -lt 128 -or $bitmap.Height -lt 128) {
      throw "GUEST_FRAME_INVALID_SIZE: $($bitmap.Width)x$($bitmap.Height)"
    }
    $sampleCount = 0
    $lit = 0
    $colours = New-Object 'System.Collections.Generic.HashSet[int]'
    for ($y = 0; $y -lt $bitmap.Height; $y += 12) {
      for ($x = 0; $x -lt $bitmap.Width; $x += 12) {
        $pixel = $bitmap.GetPixel($x, $y)
        $sampleCount++
        if (($pixel.R + $pixel.G + $pixel.B) -gt 75) { $lit++ }
        [void]$colours.Add($pixel.ToArgb())
      }
    }
    $percent = [math]::Round(100 * $lit / $sampleCount, 2)
    Write-Host "GUEST_FRAME_METRICS: $($bitmap.Width)x$($bitmap.Height), lit=$lit/$sampleCount ($percent%), colours=$($colours.Count)"
    if ($lit -lt [math]::Max(8, [int]($sampleCount * 0.004)) -or $colours.Count -lt 4) {
      throw 'GUEST_FRAME_BLACK_OR_STATIC'
    }
    Write-Host 'GUEST_FRAME_NONBLACK_PASS: genuine guest framebuffer from Play'
  } finally {
    $bitmap.Dispose()
  }
  if ($LauncherPath) { Write-Host 'PACKAGED_FRONTEND_PLAY_BOOT_PASS: launched bundled Play!, verified real guest frame' }
  Write-Host 'LIMITATION: this is a single homebrew run; input, audio and commercial games remain unverified'
} finally {
  if ($proc -and !$proc.HasExited) {
    $proc.Kill($true)
    [void]$proc.WaitForExit(5000)
  }
  Remove-Item -LiteralPath $portable -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath $portableData -Recurse -Force -ErrorAction SilentlyContinue
}
