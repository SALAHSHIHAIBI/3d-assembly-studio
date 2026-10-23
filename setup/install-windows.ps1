# Assembly Studio installer for Windows 10/11. Safe to run again.
#
#   powershell -ExecutionPolicy Bypass -File setup\install-windows.ps1          core tools + Blender app
#   powershell -ExecutionPolicy Bypass -File setup\install-windows.ps1 -Unity   also install Unity Hub
#
# Uses winget when it's there; otherwise downloads the official installers and checks their
# checksum or code signature before running them. Some steps show a Windows "allow changes" prompt.
param([switch]$Unity)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is very slow with the progress bar on
Set-Location (Join-Path $PSScriptRoot "..")

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Has($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Refresh-Path {
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
              [Environment]::GetEnvironmentVariable("Path", "User") + ";" + "$env:USERPROFILE\.local\bin"
}
$HasWinget = Has "winget"
function WingetInstall($id) {
  winget install --id $id --exact --silent --accept-package-agreements --accept-source-agreements
  if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) {  # -1978335189 = already installed
    Write-Warning "winget could not install $id (exit $LASTEXITCODE)"
  }
  Refresh-Path
}

# Downloads go to a fresh temp folder; nothing runs unless the checksum or signature matches.
$Downloads = Join-Path $env:TEMP "asm-setup"
New-Item -ItemType Directory -Force $Downloads | Out-Null
function Download($url, $name) {
  $out = Join-Path $Downloads $name
  Invoke-WebRequest $url -OutFile $out -UseBasicParsing
  return $out
}
function Assert-Sha256($file, $expected) {
  $got = (Get-FileHash $file -Algorithm SHA256).Hash
  if ($got -ne $expected.ToUpper()) { throw "Checksum mismatch for $file" }
}
function Assert-Signed($file, $publisher) {
  $sig = Get-AuthenticodeSignature $file
  if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch [regex]::Escape($publisher)) {
    throw "$file is not signed by $publisher"
  }
}
function Run($file, [string[]]$arguments) {
  $p = Start-Process $file -ArgumentList $arguments -Wait -PassThru
  if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { throw "$file failed (exit $($p.ExitCode))" }  # 3010 = restart suggested
}

Step "uv storage (kept out of AppData)"
# When Claude's desktop app runs this from the Microsoft Store/MSIX build, Windows redirects
# writes under AppData into the app's private folder, so uv's Python would be invisible
# everywhere else. Keeping uv's files in the user folder avoids that.
$uvHome = Join-Path $env:USERPROFILE ".uv"
foreach ($pair in @(@("UV_PYTHON_INSTALL_DIR", "python"), @("UV_CACHE_DIR", "cache"), @("UV_TOOL_DIR", "tools"))) {
  $dir = Join-Path $uvHome $pair[1]
  New-Item -ItemType Directory -Force $dir | Out-Null
  [Environment]::SetEnvironmentVariable($pair[0], $dir, "User")
  Set-Item "env:$($pair[0])" $dir
}
Write-Host "uv keeps Python, its cache and tools in $uvHome"

Step "uv (Python and package manager)"
Refresh-Path
if (-not (Has "uv")) {
  if ($HasWinget) { WingetInstall "astral-sh.uv" }
  else {
    # Official standalone installer: puts uv.exe in ~\.local\bin and adds it to the user PATH
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    Refresh-Path
  }
}
uv --version

Step "Microsoft Visual C++ runtime (Blender 5.x needs 14.40 or newer)"
$msvcp = Get-Item "$env:SystemRoot\System32\msvcp140.dll" -ErrorAction SilentlyContinue
if ($msvcp -and [version]$msvcp.VersionInfo.FileVersion.Split(" ")[0] -ge [version]"14.40") {
  Write-Host "Up to date: $($msvcp.VersionInfo.FileVersion.Split(' ')[0])"
} else {
  $exe = Download "https://aka.ms/vs/17/release/vc_redist.x64.exe" "VC_redist.x64.exe"
  Assert-Signed $exe "O=Microsoft Corporation"
  Run $exe @("/install", "/passive", "/norestart")
}

Step "git + git-lfs"
if (-not (Has "git")) {
  if ($HasWinget) { WingetInstall "Git.Git" }
  else {
    # Git for Windows bundles git-lfs
    $rel = Invoke-RestMethod https://api.github.com/repos/git-for-windows/git/releases/latest
    $asset = $rel.assets | Where-Object { $_.name -match '^Git-[\d.]+-64-bit\.exe$' } | Select-Object -First 1
    $exe = Download $asset.browser_download_url $asset.name
    Assert-Signed $exe "Johannes Schindelin"
    Run $exe @("/VERYSILENT", "/NORESTART", "/NOCANCEL", "/SP-", "/SUPPRESSMSGBOXES")
    Refresh-Path
  }
}
git lfs version 2>$null
if ($LASTEXITCODE -ne 0) {
  if ($HasWinget) { WingetInstall "GitHub.GitLFS" } else { Write-Warning "git-lfs missing: reinstall Git for Windows with LFS ticked" }
}
git lfs install --skip-repo | Out-Null
git --version
# Files copied from a Mac lose their executable bit on Windows; don't report that as a change.
if (Test-Path .git) { git config core.filemode false }

Step "GitHub CLI (gh, optional)"
if (Has "gh") { Write-Host "Already installed" }
elseif ($HasWinget) { WingetInstall "GitHub.cli" }
else { Write-Host "Skipped (no winget). Only needed to put the project on GitHub." }

Step "Blender app (optional: lets Claude drive Blender live)"
$blender = Get-ChildItem "$env:ProgramFiles\Blender Foundation" -Filter blender.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if ($blender) { Write-Host "Blender already installed: $($blender.FullName)" }
elseif ($HasWinget) { WingetInstall "BlenderFoundation.Blender" }
else {
  # Match the bpy series pinned in pyproject.toml (e.g. bpy==5.2.* -> latest Blender 5.2.x)
  $series = [regex]::Match((Get-Content pyproject.toml -Raw), 'bpy==(\d+\.\d+)').Groups[1].Value
  $base = "https://download.blender.org/release/Blender$series"
  $listing = (Invoke-WebRequest "$base/" -UseBasicParsing).Content
  $versions = [regex]::Matches($listing, "blender-($([regex]::Escape($series))\.\d+)-windows-x64\.msi") | ForEach-Object { [version]$_.Groups[1].Value }
  $ver = ($versions | Sort-Object -Descending | Select-Object -First 1).ToString()
  $msi = Download "$base/blender-$ver-windows-x64.msi" "blender-$ver-windows-x64.msi"
  $sums = Download "$base/blender-$ver.sha256" "blender-$ver.sha256"
  $line = Get-Content $sums | Where-Object { $_ -match 'windows-x64\.msi' } | Select-Object -First 1
  Assert-Sha256 $msi ($line -split '\s+')[0]
  Run "msiexec.exe" @("/i", "`"$msi`"", "/passive", "/norestart", "ALLUSERS=1")
}

if ($Unity) {
  Step "Unity Hub"
  if (Test-Path "$env:ProgramFiles\Unity Hub\Unity Hub.exe") { Write-Host "Unity Hub already installed" }
  elseif ($HasWinget) { WingetInstall "Unity.UnityHub" }
  else {
    $exe = Download "https://public-cdn.cloud.unity3d.com/hub/prod/UnityHubSetup.exe" "UnityHubSetup.exe"
    Assert-Signed $exe "Unity Technologies"
    Run $exe @("/S")
  }
}

Step "Python environment (Blender as a library, OpenCASCADE, ...)"
uv sync
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }

Step "Narration voice (Piper 'Cori', British English, 114 MB, public-domain recordings)"
$voice = "voices\en_GB-cori-high.onnx"
$voiceUrl = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/cori/high"
if (Test-Path $voice) { Write-Host "Already downloaded" }
else {
  New-Item -ItemType Directory -Force voices | Out-Null
  $part = Download "$voiceUrl/en_GB-cori-high.onnx" "en_GB-cori-high.onnx"
  Assert-Sha256 $part "470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903"
  Move-Item $part $voice -Force
  Invoke-WebRequest "$voiceUrl/en_GB-cori-high.onnx.json" -OutFile "$voice.json" -UseBasicParsing
}

Step "Checking everything"
.\asm.cmd doctor

Write-Host "`nDone. Next: open this folder in Claude and say 'make assembly instructions for <your STEP file>'." -ForegroundColor Green
