param(
  [Parameter(Mandatory)][string]$EngineDirectory,
  [Parameter(Mandatory)][string]$QtRoot
)
$ErrorActionPreference = 'Stop'

$target = (Resolve-Path -LiteralPath $EngineDirectory).Path
if (!(Test-Path -LiteralPath (Join-Path $target 'Play.exe') -PathType Leaf)) {
  throw 'Stage the built Play! executable before preparing the native Windows runtime'
}
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$installation = @(& $vswhere -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
if ($LASTEXITCODE -ne 0 -or $installation.Count -ne 1 -or !$installation[0]) { throw 'Could not identify Visual Studio 2022 x64 toolchain' }
$vsRoot = $installation[0].Trim()
$redistRoot = Join-Path $vsRoot 'VC\Redist\MSVC'
$versionFolders = Get-ChildItem -LiteralPath $redistRoot -Directory |
  Where-Object { $_.Name -match '^\d+\.\d+\.\d+(\.\d+)?$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'x64\Microsoft.VC143.CRT')) } |
  Sort-Object -Property @{Expression={ [version]$_.Name }} -Descending
$selected = $versionFolders | Select-Object -First 1
if (!$selected) { throw 'Official Visual Studio x64 VC143 CRT redistributables not available' }
$crt = Join-Path $selected.FullName 'x64\Microsoft.VC143.CRT'
$distributablePath = "VC/Redist/MSVC/$($selected.Name)/x64/Microsoft.VC143.CRT"
$records = foreach ($dll in @('msvcp140.dll','msvcp140_1.dll','vcruntime140.dll','vcruntime140_1.dll')) {
  $source = Join-Path $crt $dll
  $destination = Join-Path $target $dll
  if (!(Test-Path -LiteralPath $source -PathType Leaf)) { throw "Official x64 redistributable missing: $dll" }
  $signature = Get-AuthenticodeSignature -LiteralPath $source
  if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '(^|,\s*)O=Microsoft Corporation(,|$)') {
    throw "Invalid Microsoft signature for $dll (status=$($signature.Status))"
  }
  $bytes = [IO.File]::ReadAllBytes($source)
  $pe = [BitConverter]::ToInt32($bytes, 0x3c)
  if ($pe -lt 0 -or $pe -gt $bytes.Length - 6 -or
      [BitConverter]::ToUInt32($bytes, $pe) -ne 0x00004550 -or
      [BitConverter]::ToUInt16($bytes, $pe + 4) -ne 0x8664) {
    throw "Not a valid x64 PE redistributable: $dll"
  }
  $sourceDigest = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
  Copy-Item -LiteralPath $source -Destination $destination -Force
  if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $sourceDigest) {
    throw "Redistributable content changed during staging: $dll"
  }
  [ordered]@{
    file = $dll
    version = (Get-Item -LiteralPath $source).VersionInfo.FileVersion
    sha256 = $sourceDigest
    publisher = $signature.SignerCertificate.Subject
    thumbprint = $signature.SignerCertificate.Thumbprint
  }
}
[ordered]@{
  product = 'Microsoft Visual C++ Runtime for Visual Studio 2022'
  source = $distributablePath
  distribution_terms = 'https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution'
  files = @($records)
} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $target 'MSVC-REDIST.json') -Encoding utf8

# Qt's deployment utility can patch the binaries' built-in prefix. Use the
# unmodified SDK binary and an explicit relocatable configuration instead.
$qtCore = Join-Path $QtRoot 'bin/Qt5Core.dll'
if (!(Test-Path -LiteralPath $qtCore -PathType Leaf)) { throw 'Official Qt SDK Qt5Core.dll missing' }
Copy-Item -LiteralPath $qtCore -Destination (Join-Path $target 'Qt5Core.dll') -Force
@('[Paths]', 'Prefix=.', 'Plugins=.') | Set-Content -LiteralPath (Join-Path $target 'qt.conf') -Encoding ascii

# PS2 Studio explicitly uses desktop OpenGL or Vulkan. Avoid redistributing
# Qt's unused alternate ANGLE/old software renderers from the deployment tool.
foreach ($dll in @('libEGL.dll','libGLESv2.dll','d3dcompiler_47.dll','opengl32sw.dll')) {
  $file = Join-Path $target $dll
  if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file -ErrorAction Stop }
}
Write-Host "APP_LOCAL_MSVC_X64_STAGED: $distributablePath"
