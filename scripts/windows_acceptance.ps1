[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$Release,
  [string]$PreviousInstaller
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw 'This acceptance requires a native Windows PowerShell 7 process.' }
$Release = (Resolve-Path $Release).Path
if ($PreviousInstaller) { $PreviousInstaller = (Resolve-Path $PreviousInstaller).Path }
$root = Join-Path $env:LOCALAPPDATA 'Programs/AI Literary Studio'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio'
$desktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'AI Literary Studio.lnk'
if (Test-Path $root) { throw 'Do not run on an existing Studio installation.' }
if (Test-Path $reg) { throw 'Do not run with an existing Studio registration.' }
if (Test-Path $desktop) { throw 'Do not overwrite an existing Studio shortcut.' }
$work = Join-Path ([IO.Path]::GetTempPath()) ('Студия QA ' + [Guid]::NewGuid().ToString('N').Substring(0, 10))
$oldHome = $env:AI_LITERARY_STUDIO_HOME
$worker = $null
$session = $null
$origin = $null

function Wait-Result([System.Diagnostics.Process]$P, [int]$Exit, [int]$Timeout = 90000) {
  if (-not $P.WaitForExit($Timeout)) {
    & taskkill.exe /PID $P.Id /T /F 2>$null | Out-Null
    throw 'Timed out waiting for the synthetic acceptance process.'
  }
  if ($P.ExitCode -ne $Exit) { throw "Unexpected process status: $($P.ExitCode); expected $Exit." }
}
function Start-Silent([string]$Exe, [int]$Exit = 0, [string[]]$Options = @('/S')) {
  $p = Start-Process -FilePath $Exe -ArgumentList $Options -PassThru
  Wait-Result $p $Exit
}
function Test-Bundle([string]$Exe, [string]$Label) {
  $receipt = Join-Path $work "$Label-результат.txt"
  $p = Start-Process -FilePath $Exe -ArgumentList '--self-test', '--receipt', ('"{0}"' -f $receipt) -PassThru
  Wait-Result $p 0
  if (-not (Test-Path $receipt) -or (Get-Content $receipt -Raw).Trim() -ne 'PASS') { throw "Missing native receipt: $Label." }
}
function Open-Server([string]$Exe, [string]$Workspace, [switch]$Portable) {
  $options = @('--no-browser')
  $recordHome = $env:AI_LITERARY_STUDIO_HOME
  if ($Workspace) { $options += @('--workspace', ('"{0}"' -f $Workspace)); $recordHome = $Workspace }
  if ($Portable) { $options += '--portable-data'; $recordHome = Join-Path (Split-Path $Exe) 'Studio Library' }
  $script:worker = Start-Process -FilePath $Exe -ArgumentList $options -PassThru
  $portRecord = Join-Path $recordHome '.desktop-port' 
  for ($i=0; $i -lt 100; $i++) {
    if ($script:worker.HasExited) { throw 'The packaged GUI launcher stopped before startup.' }
    if (Test-Path $portRecord) {
      $loc = Get-Content $portRecord -Raw | ConvertFrom-Json
      $port = if ($loc.port) { $loc.port } else { $loc }
      try {
        $here = "http://127.0.0.1:$port"
        $null = Invoke-WebRequest -Method Head -Uri "$here/shell-health" -TimeoutSec 2
        $html = Invoke-WebRequest -Method Get -Uri "$here/" -TimeoutSec 2
        $m = [regex]::Match($html.Content, 'name="studio-session"\s+content="([A-Za-z0-9_-]+)"')
        if ($m.Success) { $script:origin=$here; $script:session=$m.Groups[1].Value; return }
      } catch { }
    }
    Start-Sleep -Milliseconds 125
  }
  throw 'Packaged launcher never exposed its private workspace.'
}
function POST([string]$Action, [hashtable]$Data = @{}) {
  Invoke-RestMethod -Method Post -Uri "$script:origin/api/$Action" -Headers @{'X-Studio-Session'=$script:session;'Accept-Language'='en'} -ContentType 'application/json; charset=utf-8' -Body (ConvertTo-Json $Data -Compress -Depth 9) -TimeoutSec 10
}
function Stop-Server {
  if ($script:worker -and -not $script:worker.HasExited) {
    if ($script:session) {
      $null = POST 'shell_exit'
      Wait-Result $script:worker 0 12000
    }
    else { & taskkill.exe /PID $script:worker.Id /T /F 2>$null | Out-Null }
  }
  $script:worker = $null
  $script:session = $null
  $script:origin = $null
}

New-Item $work -ItemType Directory | Out-Null
try {
  $env:AI_LITERARY_STUDIO_HOME = Join-Path $work 'Данные автора'
  $portable = (Get-ChildItem $Release/*-portable.zip -File).FullName
  $installer = (Get-ChildItem $Release/*-installer.zip -File).FullName
  Expand-Archive -LiteralPath $portable -DestinationPath (Join-Path $work 'portable')
  Expand-Archive -LiteralPath $installer -DestinationPath (Join-Path $work 'install')
  $setup = (Get-ChildItem "$work/install/*-setup.exe" -File).FullName
  $portableExe = Join-Path $work 'portable/AI-Literary-Studio/AI Literary Studio.exe'
  Test-Bundle $portableExe 'portable'
  Open-Server $portableExe
  $book = (POST 'create_project' @{title='Книга о льде';idea='Учебная рукопись';language='ru'}).project
  $original = 'Ёлки гнулись над мостом.'
  $null = POST 'save_scene' @{project_id=$book.id;scene_id=$book.scenes[0].id;title='Открытие';text=$original;status='draft'}
  $second = Start-Process -FilePath $portableExe -ArgumentList '--no-browser' -PassThru
  Wait-Result $second 0 8000
  if ((POST 'open_project' @{id=$book.id}).project.scenes[0].text -ne $original) { throw 'Second launch interrupted the writer.' }
  $oldProcess = $worker
  $null = POST 'shell_exit'
  Open-Server $portableExe
  Wait-Result $oldProcess 0 12000
  if ((POST 'open_project' @{id=$book.id}).project.scenes[0].text -ne $original) { throw 'Immediate relaunch did not preserve the book.' }
  Stop-Server
  Open-Server $portableExe -Portable
  if ((POST 'shell_status').workspace_mode -ne 'portable' -or @( (POST 'bootstrap').projects ).Count -ne 0) { throw 'Opt-in portable mode opened the shared library.' }
  $isolatedTitle = 'Отдельная переносная библиотека'
  $null = POST 'create_project' @{title=$isolatedTitle;idea='Portable fixture';language='ru'}
  Stop-Server
  if (-not (Test-Path (Join-Path (Split-Path $portableExe) 'Studio Library/projects'))) { throw 'Portable data was not written beside the app.' }

  if ($PreviousInstaller) {
    Start-Silent $PreviousInstaller
    $olderVersion=(Get-ItemProperty $reg).DisplayVersion
    if ($olderVersion -notin @('1.0.0','1.1.0','1.2.0')) { throw 'Expected a verified 1.0.0, 1.1.0 or 1.2.0 installer.' }
    $olderExe=if ($olderVersion -eq '1.0.0') { 'AI Literary Studio.exe' } else { 'Studio/AI Literary Studio.exe' }
    if (-not (Test-Path (Join-Path $root $olderExe))) { throw 'Previous edition did not use the expected path.' }
  }
  Start-Silent $setup
  $installedExe = Join-Path $root 'Studio/AI Literary Studio.exe'
  $uninstaller = Join-Path $root 'Studio/Uninstall.exe'
  if ((Get-ItemProperty $reg).DisplayVersion -ne '1.4.0') { throw 'Wrong installed release version.' }
  if ((New-Object -ComObject WScript.Shell).CreateShortcut($desktop).TargetPath -ne $installedExe) { throw 'Shortcut did not switch to the new edition.' }
  Test-Bundle $installedExe 'installed'
  if ($PreviousInstaller -and (Test-Path (Join-Path $root 'AI Literary Studio.exe'))) { throw 'Legacy managed executable was not retired.' }
  Open-Server $installedExe
  if ((POST 'open_project' @{id=$book.id}).project.scenes[0].text -ne $original) { throw 'Install did not preserve the portable book.' }
  Start-Silent $setup 32
  Start-Silent $uninstaller 32 @('/S', ('_?={0}' -f (Split-Path $installedExe)))
  if ((POST 'open_project' @{id=$book.id}).project.scenes[0].text -ne $original) { throw 'Refusal to update interrupted a writer.' }
  Stop-Server
  $otherData=Join-Path $work 'Другая библиотека'
  Open-Server $installedExe -Workspace $otherData
  Start-Silent $setup 32
  Stop-Server

  $env:ALS_TEST_VALUE = 'test-fixture-' + [Guid]::NewGuid().ToString('N')
  $python = Join-Path $root 'Studio/runtime/python.exe'
  $dp = @'
import os,sys
from core import vault
p={'id':'test-fixture', 'kind':'openai', 'base_url':'https://example.invalid/v1'}
key=os.environ['ALS_TEST_VALUE']
if sys.argv[1]=='put':
    vault.put(p,key)
    assert key.encode() not in vault.path(p).read_bytes()
else:
    assert vault.get(p)==key
    vault.remove(p)
'@
  & $python -c $dp put
  if ($LASTEXITCODE -ne 0) { throw 'Current-user DPAPI encryption failed.' }
  Start-Silent $setup
  & $python -c $dp read
  if ($LASTEXITCODE -ne 0) { throw 'DPAPI read after reinstall/restart failed.' }
  Set-Content -LiteralPath (Join-Path $root 'author-owned-marker.txt') -Value 'Keep this file.'
  Start-Silent $uninstaller 0
  for ($i=0; $i -lt 100 -and (Test-Path $reg); $i++) { Start-Sleep -Milliseconds 125 }
  if ((Test-Path $desktop) -or (Test-Path $reg) -or (Test-Path $installedExe) -or (Test-Path $uninstaller) -or -not (Test-Path (Join-Path $root 'author-owned-marker.txt'))) { throw 'Uninstall acceptance failed.' }
  Open-Server $portableExe
  if ((POST 'open_project' @{id=$book.id}).project.scenes[0].text -ne $original) { throw 'Uninstall lost the book.' }
  Stop-Server
  Write-Output 'PASS: actual Windows portable/installed GUIs with Unicode path, duplicate launch, immediate restart, isolated portable workspace, upgrade/repair, writer lock, same-user DPAPI across reinstall, uninstall preserving data and unrelated files.'
}
finally {
  if ($worker -and -not $worker.HasExited) { & taskkill.exe /PID $worker.Id /T /F 2>$null | Out-Null }
  if ($oldHome) { $env:AI_LITERARY_STUDIO_HOME=$oldHome } else { Remove-Item Env:AI_LITERARY_STUDIO_HOME -ErrorAction SilentlyContinue }
  Remove-Item Env:ALS_TEST_VALUE -ErrorAction SilentlyContinue
}
