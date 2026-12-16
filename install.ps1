param(
  [ValidateSet('review','apply','restore')]
  [string]$Action = 'review',
  [switch]$Yes,
  [switch]$SelfElevated,
  [string]$LogPath = ''
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$runsDir = Join-Path $root 'runs'
New-Item -ItemType Directory -Force $runsDir | Out-Null

if (-not $SelfElevated) {
  # Relaunch once with administrator rights so temporary WinUSB driver handling works.
  $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $PSCommandPath + '"'),
               '-Action', $Action, '-SelfElevated', '-LogPath', ('"' + (Join-Path $runsDir 'install-ps.log') + '"'))
  if ($Yes) { $argList += '-Yes' }
  $p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $argList -PassThru -Wait
  if (Test-Path (Join-Path $runsDir 'install-ps.log')) {
    Get-Content (Join-Path $runsDir 'install-ps.log') -Encoding UTF8
  }
  exit $p.ExitCode
}

$script:TranscriptStarted = $false
try {
  if ($LogPath) {
    Start-Transcript -Path $LogPath -Force | Out-Null
    $script:TranscriptStarted = $true
  }
  $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
  if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator rights required.' }

  # ---- Python venv + requirements ----
  $venv = Join-Path $root '.venv'
  $vpy = Join-Path $venv 'Scripts\python.exe'
  if (-not (Test-Path $vpy)) {
    $py = Get-Command 'py' -ErrorAction SilentlyContinue
    if ($py) {
      & $py.Source -3 -m venv $venv
    } else {
      $py = Get-Command 'python' -ErrorAction SilentlyContinue
      if (-not $py) { throw 'Python 3.10+ not found. Install Python 3 and re-run.' }
      & $py.Source -m venv $venv
    }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $vpy)) { throw 'Failed to create Python virtual environment.' }
  }
  $req = Join-Path $root 'requirements.txt'
  $marker = Join-Path $venv '.minss-requirements.sha256'
  $reqHash = (Get-FileHash $req -Algorithm SHA256).Hash
  $oldHash = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { '' }
  if ($oldHash -ne $reqHash) {
    Write-Host 'Installing Python dependencies into local .venv ...'
    & $vpy -m pip install --disable-pip-version-check --upgrade pip
    & $vpy -m pip install --disable-pip-version-check -r $req
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed.' }
    Set-Content -Path $marker -Value $reqHash -Encoding ascii
  }

  # ---- Windows temporary WinUSB driver handling ----
  $wdi = Join-Path $root 'vendor\wdi\x64\wdi-simple.exe'
  if (-not (Test-Path $wdi)) { throw 'Missing vendor/wdi/x64/wdi-simple.exe' }
  $script:InstalledInfs = @()
  $script:NewCerts = @()
  $beforeOem = @(Get-ChildItem (Join-Path $env:SystemRoot 'INF') -Filter 'oem*.inf' -File -ErrorAction SilentlyContinue | ForEach-Object Name)
  $beforeCert = @{}
  foreach ($store in @('Root','TrustedPublisher')) {
    Get-ChildItem "Cert:\LocalMachine\$store" -ErrorAction SilentlyContinue |
      Where-Object { $_.Subject -like '*VID_054C&PID_0C1A*' -or $_.Subject -like '*VID_054C&PID_0336*' } |
      ForEach-Object { $beforeCert["$store|$($_.Thumbprint)"] = $true }
  }

  function Get-CamDevice([string]$CameraPid) {
    @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
      Where-Object { $_.InstanceId -like "USB\VID_054C&PID_$CameraPid\*" })
  }
  function Get-CamDriver([string]$CameraPid) {
    $dev = Get-CamDevice $CameraPid
    if ($dev.Count -eq 0) { return $null }
    $id = $dev[0].InstanceId
    return [pscustomobject]@{
      InstanceId = $id
      Inf = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverInfPath -ErrorAction SilentlyContinue).Data
      Service = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Service -ErrorAction SilentlyContinue).Data
    }
  }
  function Test-UsbDriver([string]$Service) {
    return ($Service -in @('WinUSB','libusb0','libusbK'))
  }
  function Install-WinUsbDriver([string]$CameraPid) {
    $dev = Get-CamDriver $CameraPid
    if (-not $dev) { throw "Camera PID $CameraPid is not present; cannot install driver." }
    if (Test-UsbDriver $dev.Service) {
      Write-Host "PID $CameraPid already uses $($dev.Service); leaving driver untouched."
      return
    }
    $dest = Join-Path $env:TEMP ("zv1minss-wdi-" + $CameraPid)
    New-Item -ItemType Directory -Force $dest | Out-Null
    $wdiLog = Join-Path $runsDir ("wdi-" + $CameraPid + ".log")
    $wdiArgs = @('--vid','0x054C','--pid',("0x" + $CameraPid),'--type','0','--name','Sony ZV-1 Research',
                 '--manufacturer','Sony','--inf',("sony-zv1-" + $CameraPid + ".inf"),'--dest',$dest,
                 '--log','1','--timeout','60000')
    Write-Host "Installing temporary WinUSB for camera PID $CameraPid ..."
    & $wdi @wdiArgs *>> $wdiLog
    if ($LASTEXITCODE -ne 0) { throw "wdi-simple failed for PID $CameraPid (exit $LASTEXITCODE); see $wdiLog" }
    $bound = $null
    for ($i = 0; $i -lt 20; $i++) {
      Start-Sleep -Milliseconds 250
      $bound = Get-CamDriver $CameraPid
      if ($bound -and (Test-UsbDriver $bound.Service)) { break }
    }
    if (-not $bound -or -not (Test-UsbDriver $bound.Service)) {
      throw "WinUSB driver install did not bind for PID $CameraPid; see $wdiLog"
    }
    $currentOem = @(Get-ChildItem (Join-Path $env:SystemRoot 'INF') -Filter 'oem*.inf' -File | ForEach-Object Name)
    foreach ($name in $currentOem) {
      if ($beforeOem -contains $name) { continue }
      $path = Join-Path (Join-Path $env:SystemRoot 'INF') $name
      $txt = Get-Content $path -Raw -ErrorAction SilentlyContinue
      if ($txt -match ("VID_054C&PID_" + $CameraPid) -and $txt -match 'WinUSB') {
        if ($script:InstalledInfs -notcontains $name) { $script:InstalledInfs += $name }
      }
    }
    foreach ($store in @('Root','TrustedPublisher')) {
      Get-ChildItem "Cert:\LocalMachine\$store" -ErrorAction SilentlyContinue |
        Where-Object { $_.Subject -like "*PID_$CameraPid*" } |
        ForEach-Object {
          $key = "$store|$($_.Thumbprint)"
          if (-not $beforeCert.ContainsKey($key)) {
            if (-not ($script:NewCerts | Where-Object { $_.Key -eq $key })) {
              $script:NewCerts += [pscustomobject]@{ Store=$store; Thumbprint=$_.Thumbprint; Key=$key }
            }
          }
        }
    }
  }
  function Restore-WinUsbDrivers() {
    if ($script:InstalledInfs.Count -eq 0 -and $script:NewCerts.Count -eq 0) { return }
    foreach ($inf in $script:InstalledInfs) {
      $path = Join-Path (Join-Path $env:SystemRoot 'INF') $inf
      if (Test-Path $path) {
        Write-Host "Removing temporary driver package $inf ..."
        & pnputil.exe /delete-driver $inf /uninstall /force 2>&1 | Out-Null
      }
    }
    foreach ($cert in $script:NewCerts) {
      $storePath = "Cert:\LocalMachine\$($cert.Store)\$($cert.Thumbprint)"
      if (Test-Path $storePath) {
        Remove-Item -LiteralPath $storePath -Force -ErrorAction SilentlyContinue
      }
    }
    & pnputil.exe /scan-devices 2>&1 | Out-Null
    Start-Sleep -Milliseconds 800
    $after = Get-CamDriver '0C1A'
    if ($after) {
      Write-Host ("Camera driver after cleanup: inf={0} svc={1}" -f $after.Inf, $after.Service)
    } else {
      Write-Host 'Camera 0C1A device not present after cleanup (unplug/replug may be needed).'
    }
  }

  $code = 1
  try {
    $cam = Get-CamDriver '0C1A'
    if (-not $cam) {
      $svc = Get-CamDriver '0336'
      if (-not $svc) { throw 'No Sony ZV-1 camera found. Connect it in USB mass-storage mode and power it on.' }
    }
    if ($cam) { Install-WinUsbDriver '0C1A' }
    for ($attempt = 1; $attempt -le 2; $attempt++) {
      $runDir = Join-Path $runsDir ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $Action)
      $pyArgs = @((Join-Path $root 'tools\minss_installer.py'), $Action, '--output-dir', $runDir)
      if ($Yes) { $pyArgs += '--yes' }
      Write-Host ("Running: python tools/minss_installer.py {0}" -f $Action)
      & $vpy @pyArgs
      $code = $LASTEXITCODE
      if ($code -eq 0) { break }
      $svc336 = Get-CamDriver '0336'
      if ($attempt -eq 1 -and $svc336 -and -not (Test-UsbDriver $svc336.Service)) {
        Install-WinUsbDriver '0336'
        continue
      }
      break
    }
  } finally {
    Restore-WinUsbDrivers
  }
  exit $code
} catch {
  Write-Output ("ERROR: " + $_.Exception.Message)
  exit 1
} finally {
  if ($script:TranscriptStarted) { try { Stop-Transcript | Out-Null } catch {} }
}
