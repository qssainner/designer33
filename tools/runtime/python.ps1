# 33 号设计师助手 · Python 运行环境（Windows）
# 本文件必须保存为 UTF-8 带 BOM，否则 Windows PowerShell 5.1 会把中文读成乱码。
#
# 用法（由 py.cmd 转调，参数原样透传）：
#   py.cmd <脚本.py> [参数]     找到 Python 后运行脚本；找不到时：在窗口里会询问是否下载，助手调用时退出码 3
#   py.cmd --find               只输出 Python 路径，找不到退出码 3
#   py.cmd --install [--yes]    下载便携版 Python 到 %USERPROFILE%\.designer33\python（不需要管理员权限）

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$RuntimeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$D33Home = if ($env:DESIGNER33_HOME) { $env:DESIGNER33_HOME } else { Join-Path $env:USERPROFILE '.designer33' }

function Test-Py([string]$p) {
  if (-not $p -or -not (Test-Path -LiteralPath $p)) { return $false }
  if ($p -like '*\WindowsApps\*') { return $false }   # 应用商店占位程序，一调用就跳商店
  try {
    & $p -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
  } catch { return $false }
}

function Find-Python {
  $c = New-Object System.Collections.Generic.List[string]
  if ($env:DESIGNER33_PYTHON) { $c.Add($env:DESIGNER33_PYTHON) }
  $c.Add((Join-Path $D33Home 'python\python.exe'))
  $wb = Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions'
  if (Test-Path -LiteralPath $wb) {
    Get-ChildItem -LiteralPath $wb -Directory | Sort-Object Name -Descending | ForEach-Object {
      $c.Add((Join-Path $_.FullName 'python.exe')); $c.Add((Join-Path $_.FullName 'bin\python.exe'))
    }
  }
  $pyl = Get-Command py.exe -ErrorAction SilentlyContinue
  if ($pyl) {
    try { $exe = & $pyl.Source -3 -c 'import sys; print(sys.executable)' 2>$null; if ($LASTEXITCODE -eq 0 -and $exe) { $c.Add(($exe | Select-Object -First 1).Trim()) } } catch {}
  }
  foreach ($n in 'python.exe', 'python3.exe') {
    Get-Command $n -All -ErrorAction SilentlyContinue | ForEach-Object { $c.Add($_.Source) }
  }
  foreach ($pat in @("$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe")) {
    Get-ChildItem -Path $pat -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $c.Add($_.FullName) }
  }
  foreach ($p in $c) { if (Test-Py $p) { return $p } }
  return $null
}

function Read-Conf([string]$key) {
  $line = Get-Content -LiteralPath (Join-Path $RuntimeDir 'portable-python.txt') -Encoding UTF8 | Where-Object { $_ -like "$key=*" } | Select-Object -First 1
  return $line.Substring($key.Length + 1).Trim()
}

function Install-Python {
  $tag = Read-Conf 'TAG'; $ver = Read-Conf 'VERSION'
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') { 'aarch64' } else { 'x86_64' }
  $file = "cpython-$ver+$tag-$arch-pc-windows-msvc-install_only_stripped.tar.gz"
  $fileUrl = $file.Replace('+', '%2B')
  $tmp = Join-Path ([IO.Path]::GetTempPath()) ('d33py-' + [guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $tmp | Out-Null
  try {
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
    Write-Host "正在下载 Python $ver（$arch）…"
    $ok = $false
    foreach ($base in @((Read-Conf 'MIRROR'), (Read-Conf 'FALLBACK'))) {
      try {
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$tag/SHA256SUMS" -OutFile (Join-Path $tmp 'SHA256SUMS')
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$tag/$fileUrl" -OutFile (Join-Path $tmp $file)
        $ok = $true; break
      } catch { Write-Host "⚠️  从 $base 下载失败，换下一个源…" }
    }
    if (-not $ok) { throw '下载失败，请检查网络后重试（速查 RT-02）' }
    $want = (Get-Content -LiteralPath (Join-Path $tmp 'SHA256SUMS') | Where-Object { $_ -match ([regex]::Escape(" $file") + '$') } | Select-Object -First 1)
    $want = if ($want) { ($want -split '\s+')[0].ToLower() } else { '' }
    $got = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $tmp $file)).Hash.ToLower()
    if (-not $want -or $want -ne $got) { throw '文件校验不通过，已丢弃（速查 RT-02）' }
    $x = Join-Path $tmp 'x'; New-Item -ItemType Directory -Path $x | Out-Null
    & tar.exe -xzf (Join-Path $tmp $file) -C $x
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $x 'python\python.exe'))) { throw '解压失败：需要 Windows 10 1803 以上自带的 tar（速查 RT-03）' }
    New-Item -ItemType Directory -Force -Path $D33Home | Out-Null
    $dest = Join-Path $D33Home 'python'
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
    Move-Item -LiteralPath (Join-Path $x 'python') -Destination $dest
    $exe = Join-Path $dest 'python.exe'
    & $exe -c 'import sys; print("✅ Python " + sys.version.split()[0] + " 已就绪：" + sys.executable)' | Write-Host
    return $exe
  } finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
  }
}

$argv = @($args)
$yes = $argv -contains '--yes'
$argv = @($argv | Where-Object { $_ -ne '--yes' })

try {
  if ($argv.Count -ge 1 -and $argv[0] -eq '--find') {
    $p = Find-Python; if ($p) { Write-Output $p; exit 0 } else { exit 3 }
  }
  if ($argv.Count -ge 1 -and $argv[0] -eq '--install') {
    if (-not $yes -and -not [Console]::IsInputRedirected) {
      $ans = Read-Host "下载便携版 Python（约 20 MB）到 $D33Home\python？(y/n)"
      if ($ans -notin @('y', 'Y')) { Write-Host '已取消。'; exit 1 }
    }
    Install-Python | Out-Null; exit 0
  }
  if ($argv.Count -lt 1) { Write-Host '用法：py.cmd <脚本.py> [参数] | --find | --install [--yes]'; exit 2 }

  $py = Find-Python
  if (-not $py) {
    if ($yes -or $env:DESIGNER33_AUTO_INSTALL -eq '1') {
      $py = Install-Python
    } elseif (-not [Console]::IsInputRedirected) {
      Write-Host ''
      Write-Host '这台电脑还没有可用的 Python（看板和各个脚本要用）。'
      Write-Host "可以帮你下载便携版（约 20 MB，装在 $D33Home\python，不需要管理员权限，删掉该文件夹即卸载）。"
      $ans = Read-Host '现在下载吗？(y/n)'
      if ($ans -notin @('y', 'Y')) { Write-Host '已取消。之后需要时重新双击即可。'; exit 1 }
      $py = Install-Python
    } else {
      [Console]::Error.WriteLine('[33 号助手] 没有可用的 Python。请先征得用户同意，再运行：tools\runtime\py.cmd --install --yes（约 20 MB，装在用户目录，无需管理员权限）（速查 RT-01）')
      exit 3
    }
  }
  $script = $argv[0]
  $rest = @(); if ($argv.Count -gt 1) { $rest = $argv[1..($argv.Count - 1)] }
  & $py $script @rest
  exit $LASTEXITCODE
} catch {
  Write-Host "❌ $($_.Exception.Message)"
  exit 1
}
