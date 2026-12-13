# nd-worker installer for Windows (PowerShell 5 or later), llama.cpp backend (AMD, Intel or NVIDIA cards via Vulkan).
# Run in PowerShell (not as administrator):
#   & ([scriptblock]::Create((irm https://nd.tteles.dev/install.ps1))) -Token YOUR-TOKEN [-VramGB 16] [-Server URL]
# or save the file and run:  powershell -ExecutionPolicy Bypass -File install.ps1 -Token YOUR-TOKEN
# Everything goes into %USERPROFILE%\.nd-worker (or $env:ND_HOME). Running it again updates the worker and skips
# downloads that are already finished. The card's memory size is read from the registry; -VramGB (in GB) overrides it.
param(
    [Parameter(Position = 0)][string]$Token = "",
    [Parameter(Position = 1)][string]$Server = "https://nd.tteles.dev",
    [double]$VramGB = 0
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Say([string]$m) { Write-Host $m }
function Die([string]$m) { Write-Host ""; Write-Host "Cannot continue: $m" -ForegroundColor Red; exit 1 }

$Server = $Server.TrimEnd("/")
if (-not $Token) { Die "no token given. Use: & ([scriptblock]::Create((irm $Server/install.ps1))) -Token YOUR-TOKEN" }
$NdHome = if ($env:ND_HOME) { $env:ND_HOME } else { Join-Path $env:USERPROFILE ".nd-worker" }
$Dl = Join-Path $NdHome "dl"; $Models = Join-Path $NdHome "models"; $Llama = Join-Path $NdHome "llama"
$Curl = Join-Path $env:SystemRoot "System32\curl.exe"
$Tar = Join-Path $env:SystemRoot "System32\tar.exe"
$Auth = "Authorization: Bearer $Token"

# ---------------------------------------------------------------------------------------------------- checks
Say "nd-worker installer: checking this computer."
$problems = @()
if (-not [Environment]::Is64BitOperatingSystem) { $problems += " - This needs 64-bit Windows." }
if (-not (Test-Path $Curl)) { $problems += " - curl.exe is missing (it comes with Windows 10 version 1803 and later; please update Windows)." }
if (-not (Test-Path $Tar)) { $problems += " - tar.exe is missing (it comes with Windows 10 version 1803 and later; please update Windows)." }
New-Item -ItemType Directory -Force -Path $NdHome | Out-Null
$drive = (Get-Item $NdHome).PSDrive
if ($drive -and $drive.Free -lt 12GB) { $problems += " - Only $([math]::Floor($drive.Free / 1GB)) GB free on drive $($drive.Name):; 12 GB are needed." }
$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
if ($gpus.Count -eq 0) { $problems += " - No graphics card found." } else { Say ("Graphics card(s): " + ($gpus -join ", ")) }
if ($VramGB -le 0) {
    # the largest graphics adapter's memory size, as the driver records it (Win32_VideoController stops at 4 GB)
    $size = [int64]0; $cardName = ""
    Get-ItemProperty 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue |
        ForEach-Object {
            $v = $_.'HardwareInformation.qwMemorySize'
            if ($v -is [byte[]]) { $v = [BitConverter]::ToInt64($v, 0) }
            if ($v -and [int64]$v -gt $size) { $size = [int64]$v; $cardName = $_.DriverDesc }
        }
    if ($size -gt 0) {
        $VramGB = [math]::Round($size / 1GB, 1)
        Say "Graphics card memory: $VramGB GB ($cardName)."
    } else {
        Say "Could not read the graphics card's memory size; assuming 12 GB. If that is wrong, run the installer again with -VramGB <size in GB>."
    }
}
if ($VramGB -gt 0 -and $VramGB -lt 8) { $problems += " - The graphics card has $VramGB GB of memory; the worker needs at least 8 GB." }
if ($problems.Count -gt 0) {
    Write-Host ""; Write-Host "This computer cannot run the worker yet:" -ForegroundColor Red
    $problems | ForEach-Object { Write-Host $_ }; exit 1
}
foreach ($d in @($Dl, $Models, $Llama, (Join-Path $NdHome "logs"))) { New-Item -ItemType Directory -Force -Path $d | Out-Null }

# ---------------------------------------------------------------------------------------------------- helpers
function Sha256([string]$f) { (Get-FileHash -Algorithm SHA256 -Path $f).Hash.ToLower() }

# Download /dl/<path> (or a full URL) to $dest via $dest.part with resume; check the checksum if one is known.
function Get-File([string]$url, [string]$dest, [string]$sha, [long]$bytes, [bool]$useAuth = $true) {   # not "$auth": PowerShell ignores case, and $Auth is the header
    $part = "$dest.part"
    if ((Test-Path $part) -and $bytes -gt 0 -and (Get-Item $part).Length -gt $bytes) { Remove-Item $part }
    if (-not ((Test-Path $part) -and $bytes -gt 0 -and (Get-Item $part).Length -eq $bytes)) {
        $a = @("-fL", "-C", "-", "--retry", "5", "--retry-delay", "10", "--progress-bar", "-o", $part)
        if ($useAuth) { $a += @("-H", $Auth) }
        & $Curl @a $url
        if ($LASTEXITCODE -ne 0) { Die "the download of $url stopped. Run the install command again to resume it." }
    }
    if ($sha -and (Sha256 $part) -ne $sha.ToLower()) {
        Remove-Item $part; Die "the download of $url is damaged (checksum does not match). Run the install command again."
    }
    Move-Item -Force $part $dest
}

# ---------------------------------------------------------------------------------------------------- uv and Python
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
$uvLocal = Join-Path $NdHome "uv\uv.exe"
if (-not $uv -and (Test-Path $uvLocal)) { $uv = $uvLocal }
if (-not $uv) {
    Say "Installing uv (the Python package manager) into $NdHome\uv."
    $env:UV_INSTALL_DIR = Join-Path $NdHome "uv"; $env:UV_NO_MODIFY_PATH = "1"; $env:INSTALLER_NO_MODIFY_PATH = "1"
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    if (Test-Path $uvLocal) { $uv = $uvLocal } else { Die "uv could not be installed." }
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $NdHome "python"; $env:UV_CACHE_DIR = Join-Path $NdHome "cache\uv"
$Py = Join-Path $NdHome "venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Say "Creating the Python 3.12 environment."
    & $uv venv --python 3.12 (Join-Path $NdHome "venv"); if ($LASTEXITCODE -ne 0) { Die "the Python environment could not be created." }
}
Say "Installing the Python packages."
& $uv pip install --python $Py rapidocr onnxruntime pillow numpy
if ($LASTEXITCODE -ne 0) { Die "the Python packages could not be installed." }

# ---------------------------------------------------------------------------------------------------- server
Say "Contacting the server."
try { $hello = Invoke-RestMethod -Uri "$Server/api/hello" -Headers @{ Authorization = "Bearer $Token" } -TimeoutSec 60 }
catch {
    $code = $null; try { $code = [int]$_.Exception.Response.StatusCode } catch { }
    if ($code -eq 401 -or $code -eq 403) { Die "the server did not accept the token. Check that you copied the whole token." }
    if ($code) { Die "the server answered with an error ($code). Please try again later." }
    Die "could not reach $Server. Check the internet connection and try again."
}

Say "Downloading the worker."
$arch = Join-Path $Dl "nd-worker.tar.gz"
Remove-Item -Force -ErrorAction SilentlyContinue $arch, "$arch.part"
$sha = ""
try { $sha = ((& $Curl -fsS -H $Auth "$Server/dl/nd-worker.tar.gz.sha256") -split "\s+")[0] } catch { }
if ($LASTEXITCODE -ne 0) { $sha = "" }
Get-File "$Server/dl/nd-worker.tar.gz?v=$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())" $arch $sha 0
$new = Join-Path $NdHome "app.new"; $app = Join-Path $NdHome "app"; $old = Join-Path $NdHome "app.old"
if (Test-Path $new) { Remove-Item -Recurse -Force $new }
New-Item -ItemType Directory -Path $new | Out-Null
& $Tar -xzf $arch -C $new
if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $new "nd_worker.py"))) { Die "the worker archive from the server is not complete." }
if (Test-Path $old) { Remove-Item -Recurse -Force $old }
if (Test-Path $app) { Move-Item $app $old }
Move-Item $new $app
if (Test-Path $old) { Remove-Item -Recurse -Force $old }
Copy-Item -Force (Join-Path $app "nd-worker.cmd") (Join-Path $NdHome "nd-worker.cmd")

Say "Downloading the three reading models (several GB; an interrupted download resumes when you run this again)."
$gguf = @($hello.models | Where-Object { $_.path -like "*.gguf" })
if ($gguf.Count -eq 0) { Die "the server does not offer the llama.cpp model files yet. Please tell the project." }
foreach ($m in $gguf) {
    $name = Split-Path -Leaf $m.path; $dest = Join-Path $Models $name; $stamp = Join-Path $Models ".$name.sha256"
    if ((Test-Path $dest) -and (Test-Path $stamp) -and ((Get-Content -Raw $stamp).Trim() -eq $m.sha256)) { Say "  ${name}: already downloaded."; continue }
    Say "  $name"
    Get-File "$Server/dl/$($m.path)" $dest $m.sha256 ([long]$m.bytes)
    [IO.File]::WriteAllText($stamp, $m.sha256)
}

Say "Downloading llama.cpp (the program that runs the models on the graphics card)."
$llamaUrl = $null
if ($hello.settings) { $llamaUrl = $hello.settings.llamacpp_windows_url }
if (-not $llamaUrl) { Die "the server did not say where to get llama.cpp for Windows (setting llamacpp_windows_url). Please tell the project." }
$stamp = Join-Path $Llama ".source-url"
$have = (Test-Path $stamp) -and ((Get-Content -Raw $stamp).Trim() -eq $llamaUrl) -and
        (@(Get-ChildItem -Recurse -Filter llama-server.exe $Llama -ErrorAction SilentlyContinue).Count -gt 0)
if ($have) { Say "  already installed." } else {
    $zip = Join-Path $Dl "llama.zip"
    Remove-Item -Force -ErrorAction SilentlyContinue $zip, "$zip.part"
    Get-File $llamaUrl $zip "" 0 $false
    Get-ChildItem $Llama | Remove-Item -Recurse -Force
    Expand-Archive -Force -Path $zip -DestinationPath $Llama
    Remove-Item -Force $zip
    if (@(Get-ChildItem -Recurse -Filter llama-server.exe $Llama).Count -eq 0) { Die "the llama.cpp download has no llama-server.exe." }
    [IO.File]::WriteAllText($stamp, $llamaUrl)
}

# Radeon RX 6000 cards: llama.cpp's stock Vulkan attention code is slow on them, so the project builds
# one replacement file (ggml-vulkan.dll, from llama-patches/) for exactly this llama.cpp release.
$fix = $null
if ($hello.settings) { $fix = $hello.settings.llamacpp_windows_rdna2_dll }
if ($fix -and ($fix.for_url -eq $llamaUrl) -and (@($gpus | Where-Object { $_ -match 'Radeon.*\b6[4-9][0-9]{2}\b' }).Count -gt 0)) {
    $dllStamp = Join-Path $Llama ".rdna2-dll.sha256"
    if ((Test-Path $dllStamp) -and ((Get-Content -Raw $dllStamp).Trim() -eq $fix.sha256)) { Say "  Radeon RX 6000 speed-up: already installed." } else {
        Say "  Radeon RX 6000 card found: adding the project's faster Vulkan file."
        $target = @(Get-ChildItem -Recurse -Filter ggml-vulkan.dll $Llama)[0]
        if ($target) {
            $new = Join-Path $Dl "ggml-vulkan.dll"
            Get-File "$Server/dl/$($fix.path)" $new $fix.sha256 ([long]$fix.bytes)
            if (-not (Test-Path "$($target.FullName).stock")) { Copy-Item $target.FullName "$($target.FullName).stock" }
            Move-Item -Force $new $target.FullName
            [IO.File]::WriteAllText($dllStamp, $fix.sha256)
        } else { Say "  (no ggml-vulkan.dll in this llama.cpp download; left as it is.)" }
    }
}

# ---------------------------------------------------------------------------------------------------- config
$cfgPath = Join-Path $NdHome "config.json"
$cfg = @{}
if (Test-Path $cfgPath) {
    try { (Get-Content -Raw $cfgPath | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $cfg[$_.Name] = $_.Value } } catch { }
}
$cfg["token"] = $Token; $cfg["server"] = $Server; $cfg["backend"] = "llamacpp"
if ($VramGB -gt 0) { $cfg["vram_gb"] = $VramGB }
if (-not $cfg.ContainsKey("llamacpp_extra_args")) { $cfg["llamacpp_extra_args"] = @() }
[IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))

$launcher = Join-Path $NdHome "nd-worker.cmd"
Say ""
Say "Done. The worker is installed in $NdHome."
Say "Start it (it keeps working until you stop it; the first start takes a few minutes):"
Say "    & `"$launcher`" run"
Say "Stop it (or press Ctrl-C in its window):"
Say "    & `"$launcher`" stop"
Say "(In a Command Prompt window, leave out the & and the quotes are optional: $launcher run)"
