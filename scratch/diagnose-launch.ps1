# Temporary diagnostic, not part of the app. Round 2:
#   A. Which C runtime and Python files does the running app actually load?
#   B. When the app fails with "Failed to start embedded python interpreter!", can the hidden
#      reason be read by starting it from a Command Prompt? (The failure is produced on purpose here.)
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
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, uint msg, IntPtr w, IntPtr l);
  // Finds error dialogs belonging to the given processes, returns their text, and presses OK.
  public static List<string> DismissDialogs(HashSet<uint> pids) {
    var lines = new List<string>();
    EnumWindows((h, l) => {
      uint pid; GetWindowThreadProcessId(h, out pid);
      var cls = new StringBuilder(256); GetClassName(h, cls, 256);
      if (pids.Contains(pid) && IsWindowVisible(h) && cls.ToString() == "#32770") {
        EnumChildWindows(h, (c, l2) => {
          var text = new StringBuilder(2048); GetWindowText(c, text, 2048);
          var ccls = new StringBuilder(256); GetClassName(c, ccls, 256);
          if (ccls.ToString() == "Static" && text.Length > 0) lines.Add("dialog says: " + text.ToString().Trim());
          return true; }, IntPtr.Zero);
        PostMessage(h, 0x0111 /* WM_COMMAND */, (IntPtr)1 /* IDOK */, IntPtr.Zero);
        lines.Add("pressed OK");
      }
      return true; }, IntPtr.Zero);
    return lines;
  }
}
"@

function Stop-App { Get-Process HexMinDia -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 800 }
function App-Pids {
  $pids = [System.Collections.Generic.HashSet[uint32]]::new()
  foreach ($p in @(Get-Process HexMinDia -ErrorAction SilentlyContinue)) { [void]$pids.Add([uint32]$p.Id) }
  return ,$pids
}
function Start-Shell([string]$arguments) {
  $info = [System.Diagnostics.ProcessStartInfo]::new($exe, $arguments)
  $info.UseShellExecute = $true
  [void][System.Diagnostics.Process]::Start($info)
}

# ---- A. What a healthy running copy loads
Stop-App
$realTemp = [System.IO.Path]::GetFullPath($env:TEMP)
$before = @(Get-ChildItem $realTemp -Directory -Filter '_MEI*' -ErrorAction SilentlyContinue | ForEach-Object FullName)
Start-Shell ''
Start-Sleep -Seconds 8
$home1 = @(Get-ChildItem $realTemp -Directory -Filter '_MEI*' -ErrorAction SilentlyContinue | ForEach-Object FullName | Where-Object { $before -notcontains $_ }) | Select-Object -First 1
Write-Host "=== A. A healthy running copy"
Write-Host "unpacked to: $home1"
foreach ($p in @(Get-Process HexMinDia -ErrorAction SilentlyContinue)) {
  Write-Host "process $($p.Id): modules matching ucrtbase / python / vcruntime:"
  $p.Modules | Where-Object { $_.ModuleName -match '^(ucrtbase|python3|vcruntime|tcl|tk8)' } | ForEach-Object { Write-Host "    $($_.ModuleName)  $($_.FileVersionInfo.FileVersion)  $($_.FileName)" }
}
foreach ($f in @("$home1\ucrtbase.dll", "$env:SystemRoot\System32\ucrtbase.dll", "$home1\python313.dll", "$home1\VCRUNTIME140.dll")) {
  if (Test-Path $f) { $i = Get-Item $f; Write-Host ("file {0}  version {1}  {2:n0} bytes  sha256 {3}" -f $f, $i.VersionInfo.FileVersion, $i.Length, (Get-FileHash $f -Algorithm SHA256).Hash.Substring(0, 16)) }
}
Write-Host "folders on this machine's PATH that carry their own ucrtbase.dll:"
foreach ($dir in ($env:PATH -split ';' | Where-Object { $_ } | Select-Object -Unique)) {
  $candidate = Join-Path $dir 'ucrtbase.dll'
  if (Test-Path $candidate) { $i = Get-Item $candidate; Write-Host ("    {0}  version {1}  sha256 {2}" -f $candidate, $i.VersionInfo.FileVersion, (Get-FileHash $candidate -Algorithm SHA256).Hash.Substring(0, 16)) }
}

$backup = Join-Path $env:RUNNER_TEMP 'mei-backup'
if ($home1) { Copy-Item $home1 $backup -Recurse -Force }
foreach ($p in @(Get-Process HexMinDia -ErrorAction SilentlyContinue)) { [void]$p.CloseMainWindow() }
Start-Sleep -Seconds 6
Stop-App

# ---- B. Produce the failure on purpose, then try to read the hidden reason
# Old unpack folder present but without the standard library, and the three variables a running
# copy leaves behind: this gave "Failed to start embedded python interpreter!" in round 1.
Remove-Item $home1 -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item $backup $home1 -Recurse -Force
Remove-Item (Join-Path $home1 'base_library.zip') -Force
$env:_PYI_ARCHIVE_FILE = $exe; $env:_PYI_APPLICATION_HOME_DIR = $home1; $env:_PYI_PARENT_PROCESS_LEVEL = '1'

function Try-Capture([string]$label, [string]$commandLine, [string]$outFile) {
  Write-Host ""; Write-Host "=== $label"
  Write-Host "    command: $commandLine"
  Stop-App
  Remove-Item $outFile -Force -ErrorAction SilentlyContinue
  $info = [System.Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\cmd.exe", "/c `"$commandLine`"")
  $info.UseShellExecute = $false
  $info.RedirectStandardOutput = $true
  $info.RedirectStandardError = $true
  $info.WorkingDirectory = $env:RUNNER_TEMP
  $proc = [System.Diagnostics.Process]::Start($info)
  $stdout = $proc.StandardOutput.ReadToEndAsync(); $stderr = $proc.StandardError.ReadToEndAsync()
  $pressed = $false
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    foreach ($line in [Win]::DismissDialogs((App-Pids))) { Write-Host "    $line"; if ($line -eq 'pressed OK') { $pressed = $true } }
    if ($proc.HasExited) { break }
  }
  if (-not $proc.HasExited) { Write-Host "    the command did not finish in 30 s; stopping it"; Stop-App; try { $proc.Kill($true) } catch {} }
  Start-Sleep -Milliseconds 500
  Write-Host "    command finished: $($proc.HasExited)   exit code: $(if ($proc.HasExited) { $proc.ExitCode })   dialog dismissed: $pressed"
  $text = ''
  try { $text = ($stdout.Result + $stderr.Result) } catch {}
  if ($outFile -and (Test-Path $outFile)) { $text += (Get-Content $outFile -Raw) }
  if ([string]::IsNullOrWhiteSpace($text)) { Write-Host "    CAPTURED: nothing" }
  else { Write-Host "    CAPTURED:"; foreach ($l in ($text -split "`r?`n")) { if ($l.Trim()) { Write-Host "      | $l" } } }
}

$out = Join-Path $env:RUNNER_TEMP 'hex-error.txt'
Try-Capture "B1. Two typed lines, piped to 'more' (what I would ask a person to type)" "cd /d `"%ProgramFiles%\Hex*`" && HexMinDia --self-test 2>&1 | more" ''
Try-Capture "B2. Same without --self-test" "cd /d `"%ProgramFiles%\Hex*`" && HexMinDia 2>&1 | more" ''
Try-Capture "B3. Error output sent to a file" "cd /d `"%ProgramFiles%\Hex*`" && HexMinDia --self-test 2> `"$out`"" $out
Try-Capture "B4. All output sent to a file" "`"$exe`" --self-test > `"$out`" 2>&1" $out

Remove-Item Env:_PYI_ARCHIVE_FILE, Env:_PYI_APPLICATION_HOME_DIR, Env:_PYI_PARENT_PROCESS_LEVEL -ErrorAction SilentlyContinue
Remove-Item $home1 -Recurse -Force -ErrorAction SilentlyContinue

# ---- C. The same typed lines against a healthy start, to see what a working app prints
Try-Capture "C1. Healthy start, two typed lines piped to 'more'" "cd /d `"%ProgramFiles%\Hex*`" && HexMinDia --self-test 2>&1 | more" ''
Stop-App
Write-Host ""; Write-Host "done"
