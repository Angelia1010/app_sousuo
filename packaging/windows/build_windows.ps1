<#
  一键打包 Windows 安装包。
  用法（在仓库根目录，PowerShell）：
      powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1
  可选参数：
      -Version 0.2.0      安装包版本号
      -SkipInstaller      只出 PyInstaller 绿色版（build\dist\MallAISearch），不生成 setup.exe
      -SmokeTest          打包后启动 exe 检查 /api/health
  产物：
      build\installer\MallAISearch-Setup-<版本>.exe   安装包
      build\MallAISearch-<版本>-portable.zip           免安装绿色版
  需要：Python 3.10+、Node.js 18+；Inno Setup 6 未安装时会尝试用 winget / choco 自动安装。
#>
param(
  [string]$Version = "0.1.0",
  [switch]$SkipInstaller,
  [switch]$SmokeTest
)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Run($exe, [string[]]$argList) {
  & $exe @argList
  if ($LASTEXITCODE -ne 0) { throw "命令失败（退出码 $LASTEXITCODE）：$exe $($argList -join ' ')" }
}

Step "检查 Python 和 Node.js"
$py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $py) { throw "未找到 python，请安装 Python 3.10+ 并勾选 Add to PATH" }
Run python @("-c", "import sys; assert sys.version_info >= (3, 10), sys.version; print(sys.version)")
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "未找到 npm，请安装 Node.js 18+" }
Run node @("--version")

Step "创建打包用虚拟环境并安装依赖"
$venv = Join-Path $Root ".build-venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { Run python @("-m", "venv", $venv) }
$vpy = "$venv\Scripts\python.exe"
Run $vpy @("-m", "pip", "install", "--upgrade", "pip", "--quiet")
Run $vpy @("-m", "pip", "install", "-r", "backend\requirements.txt", "pyinstaller>=6.6", "--quiet")

Step "构建前端"
Push-Location frontend
if (Test-Path package-lock.json) { Run npm @("ci", "--no-audit", "--no-fund") } else { Run npm @("install", "--no-audit", "--no-fund") }
Run npm @("run", "build")
Pop-Location

Step "数据入库（Excel -> SQLite）"
Push-Location backend
$env:APP_HOME = ""
Run $vpy @("-m", "app.ingest")
Pop-Location

Step "PyInstaller 打包"
if (Test-Path build\dist\MallAISearch) { Remove-Item -Recurse -Force build\dist\MallAISearch }
Run $vpy @("-m", "PyInstaller", "packaging\windows\MallAISearch.spec", "--noconfirm", "--distpath", "build\dist", "--workpath", "build\work")
$exe = "build\dist\MallAISearch\MallAISearch.exe"
if (-not (Test-Path $exe)) { throw "未生成 $exe" }

Step "生成绿色版 zip"
$zip = "build\MallAISearch-$Version-portable.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path build\dist\MallAISearch\* -DestinationPath $zip

if ($SmokeTest) {
  Step "冒烟测试：启动 exe 并请求 /api/health"
  $home2 = Join-Path $env:TEMP "MallAISearch-smoke"
  if (Test-Path $home2) { Remove-Item -Recurse -Force $home2 }
  $env:APP_HOME = $home2; $env:NO_BROWSER = "1"; $env:PORT = "18765"
  $p = Start-Process -FilePath $exe -PassThru -WindowStyle Hidden
  try {
    $ok = $false
    for ($i = 0; $i -lt 60; $i++) {
      Start-Sleep -Seconds 1
      try {
        $h = Invoke-RestMethod "http://127.0.0.1:18765/api/health" -TimeoutSec 3
        if ($h.ok) { $ok = $true; break }
      } catch { }
    }
    if (-not $ok) { throw "exe 启动后 60 秒内 /api/health 无响应" }
    $page = Invoke-WebRequest "http://127.0.0.1:18765/" -UseBasicParsing -TimeoutSec 5
    if ($page.StatusCode -ne 200) { throw "首页返回 $($page.StatusCode)" }
    $body = @{ q = "三千以内拍照好的手机" } | ConvertTo-Json
    $r = Invoke-RestMethod "http://127.0.0.1:18765/api/search" -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
    if ($r.mode -ne "ai" -or $r.total -lt 1) { throw "搜索结果异常：mode=$($r.mode) total=$($r.total)" }
    Write-Host "冒烟测试通过：商品 $($h.data.rows) 行，搜索返回 $($r.total) 款" -ForegroundColor Green
  } finally {
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    Remove-Item Env:APP_HOME, Env:NO_BROWSER, Env:PORT -ErrorAction SilentlyContinue
  }
}

if ($SkipInstaller) { Write-Host "`n完成（未生成安装包）：$exe" -ForegroundColor Green; exit 0 }

Step "生成安装包（Inno Setup）"
$iscc = @(
  "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
  "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
  "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) {
  Write-Host "未找到 Inno Setup 6，尝试自动安装…"
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
  } elseif (Get-Command choco -ErrorAction SilentlyContinue) {
    choco install innosetup -y --no-progress | Out-Host
  }
  $iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
  ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if (-not $iscc) { throw "未找到 Inno Setup 6（ISCC.exe）。请从 https://jrsoftware.org/isdl.php 安装后重试，或加 -SkipInstaller 只出绿色版" }
Run $iscc @("/Qp", "/DAppVersion=$Version", "packaging\windows\installer.iss")

$setup = "build\installer\MallAISearch-Setup-$Version.exe"
Write-Host "`n完成：" -ForegroundColor Green
Write-Host "  安装包：$((Resolve-Path $setup).Path)"
Write-Host "  绿色版：$((Resolve-Path $zip).Path)"
