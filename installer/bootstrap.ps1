# bootstrap.ps1 - sets up the speech engine for ERS Dictate / Whiskers.
# Runs hidden from the installer, which shows a progress page. It reports through
# two small files instead of a console window:
#   StatusFile:  "<percent>|<message>"            (rewritten as it goes)
#   DoneFile:    "ok"  or  "fail|<what>;<what>"   (written once, at the end)
# Model weights are downloaded by the installer itself; this script prepares
# Python, PyTorch (GPU or CPU build), app packages and the writing assistant model.
param(
    [Parameter(Mandatory)] [string]$AppDir,
    [ValidateSet('ers','whiskers')] [string]$Edition = 'ers',
    [string]$Models = '',
    [ValidateSet('auto','cuda','cpu')] [string]$Device = 'auto',
    [switch]$Assistant,
    [string]$LlmModel = '',
    [string]$StatusFile = '',
    [string]$DoneFile = ''
)

$ErrorActionPreference = 'Continue'
$AppName  = @{ ers = 'ERS Dictate'; whiskers = 'Whiskers' }[$Edition]
$DataDir  = Join-Path $env:LOCALAPPDATA $AppName
$ModelDir = Join-Path $DataDir 'models'
$Env      = Join-Path $AppDir 'env'
$Py       = Join-Path $Env 'Scripts\python.exe'
$Uv       = Join-Path $AppDir 'uv.exe'
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
$log = Join-Path $DataDir 'setup.log'
$failed = New-Object System.Collections.Generic.List[string]

function Status([int]$pct, [string]$msg) {
    "$(Get-Date -Format s)  [$pct%] $msg" | Add-Content $log
    if ($StatusFile) { Set-Content -Path $StatusFile -Value "$pct|$msg" -Encoding ASCII }
}
function Run([string]$exe, [string[]]$argv) {
    & $exe @argv *>> $log
    return $LASTEXITCODE
}

try {
    # --- hardware ---------------------------------------------------------
    Status 2 'Checking hardware...'
    $cc = 0
    if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
        $line = & nvidia-smi --query-gpu=compute_cap --format=csv,noheader,nounits 2>$null | Select-Object -First 1
        if ($line) { $cc = [double]($line.Trim()) }
    }
    if ($Device -eq 'auto') { if ($cc -ge 5.0) { $Device = 'cuda' } else { $Device = 'cpu' } }
    if ($Device -eq 'cuda' -and $cc -lt 5.0) { $Device = 'cpu' }
    "Device: $Device (compute capability $cc)" | Add-Content $log

    # --- Python ------------------------------------------------------------
    Status 5 'Installing Python 3.11 (private copy for this app)...'
    if (-not (Test-Path $Py)) { [void](Run $Uv @('venv', '--python', '3.11', $Env)) }
    if (-not (Test-Path $Py)) { $failed.Add('Python could not be installed'); throw 'no python' }

    # --- PyTorch -------------------------------------------------------------
    if ($Device -eq 'cuda') {
        $torchIndex = 'https://download.pytorch.org/whl/cu128'
        Status 15 'Downloading the speech engine for your NVIDIA graphics card (about 2.5 GB)...'
    } else {
        $torchIndex = 'https://download.pytorch.org/whl/cpu'
        Status 15 'Downloading the speech engine for your processor (about 200 MB)...'
    }
    if ((Run $Uv @('pip', 'install', '--python', $Py, 'torch==2.8.0', '--index-url', $torchIndex)) -ne 0) {
        $failed.Add('Speech engine (PyTorch)')
    }

    # --- app packages -----------------------------------------------------------
    Status 55 'Installing app components...'
    if ((Run $Uv @('pip', 'install', '--python', $Py, '-r', (Join-Path $AppDir 'requirements.txt'),
                   '--extra-index-url', $torchIndex, '--index-strategy', 'unsafe-best-match')) -ne 0) {
        $failed.Add('App components')
    }

    # --- per-model runtime files ------------------------------------------------
    # The installer downloads the weights; fetch each model's small runtime/ folder too.
    Status 70 'Finishing the speech models...'
    $hf = Join-Path $Env 'Scripts\hf.exe'
    $repoFor = @{ base = 'Underdog-Bark-3.0'; plus = 'Underdog-Bark-3.0-Plus'; clean = 'Underdog-Bark-3.0-Clean'; pro = 'Underdog-Bark-3.0-Pro' }
    foreach ($v in ($Models.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $repoFor.ContainsKey($_) })) {
        $dest = Join-Path $ModelDir $v
        foreach ($org in 'ConwayResearch', 'LoyalAI') {
            if ((Run $hf @('download', "$org/$($repoFor[$v])", '--local-dir', $dest, '--include', 'runtime/*', '--include', 'LICENSE', '--include', 'README.md')) -eq 0) { break }
        }
    }
    # Bark's loader reads NVIDIA's processor config on first use; cache it so the
    # first dictation also works offline.
    Status 78 'Caching speech settings for offline use...'
    [void](Run $hf @('download', 'nvidia/parakeet-tdt-0.6b-v3', '--include', '*.json'))

    # --- writing assistant model -----------------------------------------------
    if ($Assistant -and $LlmModel) {
        # "office,creative" tags, e.g. "phi4-mini,gemma3:4b" or "gemma3:1b,gemma3:1b"
        $tags = @($LlmModel.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        $ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
        if (-not (Test-Path $ollama)) { $c = Get-Command ollama -ErrorAction SilentlyContinue; if ($c) { $ollama = $c.Source } }
        if (Test-Path $ollama) {
            Start-Process $ollama -ArgumentList 'serve' -WindowStyle Hidden -ErrorAction SilentlyContinue
            Start-Sleep 3
            $i = 0
            foreach ($t in ($tags | Select-Object -Unique)) {
                $i++
                Status (80 + 7 * $i) "Downloading writing model $t ($i of $(@($tags | Select-Object -Unique).Count))..."
                if ((Run $ollama @('pull', $t)) -ne 0) { $failed.Add("Writing model $t") }
            }
        } else {
            $failed.Add('Writing assistant runtime (Ollama) not found')
        }
        $settings = Join-Path $DataDir 'settings.json'
        if (-not (Test-Path $settings)) {
            $office = $tags[0]; $creative = if ($tags.Count -gt 1) { $tags[1] } else { $tags[0] }
            "{`"llm_model`": `"$office`", `"llm_creative`": `"$creative`"}" | Set-Content $settings -Encoding UTF8
        }
    }

    Status 96 'Checking everything works...'
    & $Py -m app.main --profile $Edition --check *>> $log
    Status 100 'Done'
}
catch {
    "ERROR: $_" | Add-Content $log
}
finally {
    if ($DoneFile) {
        if ($failed.Count -eq 0) { Set-Content -Path $DoneFile -Value 'ok' -Encoding ASCII }
        else { Set-Content -Path $DoneFile -Value ('fail|' + ($failed -join ';')) -Encoding ASCII }
    }
}
