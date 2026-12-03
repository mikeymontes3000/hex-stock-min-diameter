# Temporary diagnostic, not part of the app: starts the published 1.1.0 install in the ways a
# person's PC does, and reports whether it starts or shows an error dialog.
$ErrorActionPreference = 'Continue'
$exe = Join-Path $env:ProgramFiles 'Hex Stock Min Diameter Calculator\HexMinDia.exe'
$env:HEXSTOCK_NO_UPDATE_CHECK = '1'

Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class Win {
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  public static List<string> Dump(HashSet<uint> pids) {
    var lines = new List<string>();
    EnumWindows((h, l) => {
      uint pid; GetWindowThreadProcessId(h, out pid);
      if (pids.Contains(pid) && IsWindowVisible(h)) {
        var title = new StringBuilder(512); GetWindowText(h, title, 512);
        var cls = new StringBuilder(256); GetClassName(h, cls, 256);
        lines.Add("window pid=" + pid + " class=" + cls + " title=[" + title + "]");
        EnumChildWindows(h, (c, l2) => {
          var text = new StringBuilder(2048); GetWindowText(c, text, 2048);
          var ccls = new StringBuilder(256); GetClassName(c, ccls, 256);
          if (text.Length > 0) lines.Add("    " + ccls + ": [" + text + "]");
          return true; }, IntPtr.Zero);
      }
      return true; }, IntPtr.Zero);
    return lines;
  }
}
"@

function Stop-App { Get-Process HexMinDia -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 800 }

function Show-Windows {
  $procs = @(Get-Process HexMinDia -ErrorAction SilentlyContinue)
  $pids = [System.Collections.Generic.HashSet[uint32]]::new()
  foreach ($p in $procs) { [void]$pids.Add([uint32]$p.Id) }
  foreach ($line in [Win]::Dump($pids)) { Write-Host "      $line" }
}

# Starts the app with $start, then waits: a healthy --self-test run exits by itself in a few seconds.
function Test-Launch([string]$label, [scriptblock]$start, [int]$seconds = 40) {
  Write-Host ""
  Write-Host "=== $label"
  Stop-App
  $began = Get-Date
  try { & $start } catch { Write-Host "   could not start: $_"; return }
  $seen = $false
  while (((Get-Date) - $began).TotalSeconds -lt $seconds) {
    Start-Sleep -Milliseconds 400
    $count = @(Get-Process HexMinDia -ErrorAction SilentlyContinue).Count
    if ($count -gt 0) { $seen = $true }
    if ($seen -and $count -eq 0) { break }
  }
  $count = @(Get-Process HexMinDia -ErrorAction SilentlyContinue).Count
  if (-not $seen) { Write-Host "   RESULT: the app never appeared as a process" }
  elseif ($count -eq 0) { Write-Host ("   RESULT: started and exited by itself after {0:n1} s" -f ((Get-Date) - $began).TotalSeconds) }
  else { Write-Host "   RESULT: STILL OPEN after $seconds s ($count processes). Windows it is showing:"; Show-Windows }
  Stop-App
}

function Start-Shell([string]$arguments) {
  # ShellExecute: no console and no standard handles, like a double-click or a Start menu launch.
  $info = [System.Diagnostics.ProcessStartInfo]::new($exe, $arguments)
  $info.UseShellExecute = $true
  $script:last = [System.Diagnostics.Process]::Start($info)
}

Write-Host "exe: $exe  exists: $(Test-Path $exe)"
Write-Host "Windows: $([System.Environment]::OSVersion.VersionString)   ACP: $((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Nls\CodePage').ACP)"
Write-Host "TEMP: $env:TEMP"
Write-Host "explorer running: $(@(Get-Process explorer -ErrorAction SilentlyContinue).Count)   user: $env:USERNAME"
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
Write-Host "admin: $(([System.Security.Principal.WindowsPrincipal]$identity).IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator))"
Write-Host "files next to the exe: $(@(Get-ChildItem (Split-Path $exe) | ForEach-Object Name) -join ', ')"

# ---- 1. The way the build already starts it, and the ways a person does
Test-Launch "1a. As the build does: started from this script with its console handles" {
  $p = Start-Process -FilePath $exe -ArgumentList '--self-test' -PassThru; $null = $p.Handle; $script:last = $p
}
if ($script:last) { $script:last.WaitForExit(1000) | Out-Null; Write-Host "   exit code: $($script:last.ExitCode)" }

Test-Launch "1b. Like a double-click: ShellExecute, no console, no standard handles" { Start-Shell '--self-test' }
if ($script:last) { $script:last.WaitForExit(1000) | Out-Null; Write-Host "   exit code: $($script:last.ExitCode)" }

$shortcut = Join-Path $env:TEMP 'hex-selftest.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut); $link.TargetPath = $exe; $link.Arguments = '--self-test'; $link.Save()
Test-Launch "1c. Through Windows Explorer, from a shortcut" { Start-Process explorer.exe -ArgumentList "`"$shortcut`"" }

Test-Launch "1d. With a restricted (non-admin) token: runas /trustlevel" { & runas.exe /trustlevel:0x20000 "`"$exe`" --self-test" | Out-Host }

Test-Launch "1e. Like a double-click, no --self-test (window should stay open)" { Start-Shell '' } 15

# ---- 2. Unusual temporary folders
$realTemp = $env:TEMP
$short = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($realTemp).ShortPath
Write-Host ""; Write-Host "short form of TEMP: $short"
$env:TEMP = $short; $env:TMP = $short
Test-Launch "2a. TEMP given in its short 8.3 form" { Start-Shell '--self-test' }
$odd = 'C:\Users\Public\Tëmp folder (1)'
New-Item -ItemType Directory -Force -Path $odd | Out-Null
$env:TEMP = $odd; $env:TMP = $odd
Test-Launch "2b. TEMP with a space, brackets and an accented letter" { Start-Shell '--self-test' }
$env:TEMP = $realTemp; $env:TMP = $realTemp

# ---- 3. Started by something that was itself started by a running copy of the app
# A running copy leaves these three variables in the environment of anything it starts.
Stop-App
$before = @(Get-ChildItem $realTemp -Directory -Filter '_MEI*' -ErrorAction SilentlyContinue | ForEach-Object FullName)
Start-Shell ''
Start-Sleep -Seconds 8
$home1 = @(Get-ChildItem $realTemp -Directory -Filter '_MEI*' -ErrorAction SilentlyContinue | ForEach-Object FullName | Where-Object { $before -notcontains $_ }) | Select-Object -First 1
Write-Host ""; Write-Host "a running copy unpacked itself to: $home1"
Write-Host "   contents: $(@(Get-ChildItem $home1 -ErrorAction SilentlyContinue | ForEach-Object Name) -join ', ')"
$backup = Join-Path $env:RUNNER_TEMP 'mei-backup'
if ($home1) { Copy-Item $home1 $backup -Recurse -Force }

function With-AppEnvironment([scriptblock]$body) {
  $env:_PYI_ARCHIVE_FILE = $exe; $env:_PYI_APPLICATION_HOME_DIR = $home1; $env:_PYI_PARENT_PROCESS_LEVEL = '1'
  try { & $body } finally { Remove-Item Env:_PYI_ARCHIVE_FILE, Env:_PYI_APPLICATION_HOME_DIR, Env:_PYI_PARENT_PROCESS_LEVEL -ErrorAction SilentlyContinue }
}

Write-Host ""; Write-Host "=== 3a. Second copy started with the first copy's environment, first copy still open"
With-AppEnvironment { Start-Shell '--self-test' }
Start-Sleep -Seconds 12
$open = @(Get-Process HexMinDia -ErrorAction SilentlyContinue)
Write-Host "   processes now: $($open.Count)  (2 = only the first copy is left, so the second ran and exited)"
Show-Windows

# Close the first copy the normal way, so it removes its unpacked folder
foreach ($p in @(Get-Process HexMinDia -ErrorAction SilentlyContinue)) { [void]$p.CloseMainWindow() }
Start-Sleep -Seconds 6
Stop-App
Write-Host ""; Write-Host "first copy closed. its unpacked folder still exists: $(Test-Path $home1)"
if (Test-Path $home1) { Write-Host "   left behind: $(@(Get-ChildItem $home1 -Recurse -File | ForEach-Object Name) -join ', ')" }

With-AppEnvironment {
  Test-Launch "3b. New copy started with the closed copy's environment (its folder as the closed copy left it)" { Start-Shell '--self-test' } 25
}

Remove-Item $home1 -Recurse -Force -ErrorAction SilentlyContinue
if (Test-Path $backup) {
  Copy-Item $backup $home1 -Recurse -Force
  Remove-Item (Join-Path $home1 'base_library.zip') -Force -ErrorAction SilentlyContinue
  With-AppEnvironment {
    Test-Launch "3c. Same, but the old folder is still there without base_library.zip" { Start-Shell '--self-test' } 25
  }
  Remove-Item $home1 -Recurse -Force -ErrorAction SilentlyContinue
  New-Item -ItemType Directory -Force -Path $home1 | Out-Null
  With-AppEnvironment {
    Test-Launch "3d. Same, but the old folder is still there and empty" { Start-Shell '--self-test' } 25
  }
  Remove-Item $home1 -Recurse -Force -ErrorAction SilentlyContinue
  With-AppEnvironment {
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    Test-Launch "3e. As 3b, plus PYINSTALLER_RESET_ENVIRONMENT=1 (the documented way to start a fresh copy)" { Start-Shell '--self-test' } 25
    Remove-Item Env:PYINSTALLER_RESET_ENVIRONMENT -ErrorAction SilentlyContinue
  }
}
Stop-App
Write-Host ""; Write-Host "done"
