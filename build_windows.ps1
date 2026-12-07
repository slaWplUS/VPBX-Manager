# Buduje VPBX Manager dla Windows jako JEDEN plik: dist\VPBX-Manager.exe.
# Uruchom w katalogu projektu:
#   powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
# Opcja -Console zostawia okno konsoli (do diagnozy bledow startu).
param([switch]$Console)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Test-GoodPython([string[]]$cmd) {
    # Zwykly (nie free-threading "t") CPython 3.10+. Dla wersji "t" brak pakietow lameenc/numpy.
    $check = "import sys,sysconfig; ok = sys.version_info >= (3,10) and not sysconfig.get_config_var('Py_GIL_DISABLED'); print('OK' if ok else 'BAD')"
    try {
        $exe = $cmd[0]; $rest = @(); if ($cmd.Count -gt 1) { $rest = $cmd[1..($cmd.Count - 1)] }
        $out = & $exe @rest -c $check 2>$null
        return ($LASTEXITCODE -eq 0 -and "$out".Trim() -eq "OK")
    } catch { return $false }
}

$venvPy = ".\.venv\Scripts\python.exe"

# 1. Srodowisko .venv na zwyklym Pythonie (free-threading 3.14t nie dziala z lameenc).
if ((Test-Path $venvPy) -and -not (Test-GoodPython @($venvPy))) {
    Write-Host "Obecne .venv jest na Pythonie free-threading lub za starym - tworze je od nowa."
    Remove-Item -Recurse -Force .\.venv
}
if (-not (Test-Path $venvPy)) {
    $base = $null
    foreach ($v in @("-3.14", "-3.13", "-3.12", "-3.11", "-3.10")) {
        if (Test-GoodPython @("py", $v)) { $base = @("py", $v); break }
    }
    if (-not $base) {
        throw "Nie znaleziono zwyklego Pythona 3.10-3.14 (py launcher). Zainstaluj Pythona z python.org (bez opcji free-threaded)."
    }
    Write-Host "Tworze .venv: $($base -join ' ')"
    & $base[0] $base[1] -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Nie udalo sie utworzyc .venv" }
}

# 2. Pakiety.
& $venvPy -m pip install --upgrade pip
& $venvPy -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Instalacja pakietow nie powiodla sie" }

# 3. Czyste budowanie.
foreach ($p in @("build", "dist\VPBX-Manager", "dist\VPBX-Manager.exe", "VPBX-Manager.spec")) {
    if (Test-Path $p) { Remove-Item -Recurse -Force $p }
}

$piArgs = @(
    "--noconfirm", "--clean", "--onefile", "--name", "VPBX-Manager",
    "--collect-all", "customtkinter",
    "--collect-all", "tkcalendar",
    "--hidden-import", "babel.numbers",
    "--collect-all", "keyring",
    "--hidden-import", "keyring.backends.Windows",
    # certyfikaty systemowe (core/ssl_setup.py) i strefy czasowe (Europe/Warsaw)
    "--collect-all", "truststore",
    "--collect-all", "tzdata",
    # lokalny TTS Wilga - importowany leniwie, PyInstaller sam go nie znajdzie.
    # Sam model NIE jest w exe: uzytkownik pobiera go przyciskiem w aplikacji.
    "--collect-all", "wilga",
    "--collect-all", "onnxruntime",
    "--hidden-import", "lameenc",
    "--hidden-import", "numpy",
    "--add-data", "assets\fonts;assets\fonts"
)
if (-not $Console) { $piArgs += "--windowed" }
$piArgs += "main.py"

& $venvPy -m PyInstaller @piArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller zakonczyl sie bledem" }

Write-Host ""
Write-Host "Gotowe: $PSScriptRoot\dist\VPBX-Manager.exe"
Write-Host "Na inny komputer kopiujesz tylko ten jeden plik. Model Wilga pobiera sie przyciskiem w aplikacji."
