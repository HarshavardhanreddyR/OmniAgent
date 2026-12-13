[CmdletBinding()]
param(
    [ValidateRange(1024,65490)][int]$Port = 8765,
    [switch]$NoBrowser,
    [string]$Python,
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$probe = @'
import hashlib, importlib, importlib.metadata, json, pathlib, sys
assert sys.version_info >= (3,11), 'Python 3.11+ required'
for module in ('pdfplumber','pypdfium2','PIL','openpyxl','xlrd','docx'):
    importlib.import_module(module)
required=pathlib.Path(sys.argv[1])/'studio'/'requirements.txt'
if required.exists():
    for line in required.read_text(encoding='utf-8-sig').splitlines():
        if '==' in line and not line.lstrip().startswith('#'):
            name,version=line.strip().split('==',1)
            actual=importlib.metadata.version(name)
            assert actual==version, name+' requires '+version+', found '+actual
root=pathlib.Path(sys.argv[1]).resolve()
print(json.dumps(dict(python=sys.executable,instance=hashlib.sha256(str(root).encode()).hexdigest()[:16])))
'@

function Get-Ready([int]$Number) {
    try {
        $request = [Net.HttpWebRequest]::Create("http://127.0.0.1:$Number/api/ready")
        $request.Proxy = $null
        $request.Timeout = 600
        $request.ReadWriteTimeout = 600
        $request.AllowAutoRedirect = $false
        $response = $request.GetResponse()
        try {
            if ([int]$response.StatusCode -ne 200) { return $null }
            $reader = New-Object IO.StreamReader($response.GetResponseStream(),[Text.Encoding]::UTF8)
            try { return ($reader.ReadToEnd() | ConvertFrom-Json) } finally { $reader.Dispose() }
        } finally { $response.Dispose() }
    } catch { return $null }
}

function Test-Free([int]$Number) {
    $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback,$Number)
    try { $listener.Start(); return $true } catch { return $false } finally { $listener.Stop() }
}

try {
    if (-not (Test-Path -LiteralPath (Join-Path $root 'studio\__main__.py'))) {
        throw '找不到 studio 模块。请将完整项目解压后，保留启动器与 scripts、studio 的目录关系。'
    }
    $candidates = @()
    if ($Python) {
        $candidates += $Python
    } else {
        $candidates += (Join-Path $root '.venv\Scripts\python.exe')
        $candidates += (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
        foreach ($name in @('python.exe','python3.exe')) {
            $command = Get-Command $name -ErrorAction SilentlyContinue
            if ($command) { $candidates += $command.Source }
        }
        $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
        if ($launcher -and $launcher.Source -notlike '*\WindowsApps\*') {
            # List installed interpreters only; never request a launcher install.
            $previousPreference = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            $listed = & $launcher.Source -0p 2>$null
            $ErrorActionPreference = $previousPreference
            foreach ($line in $listed) {
                if ("$line" -match '([A-Za-z]:\\.+?python(?:[0-9.]*)?\.exe)\s*$') { $candidates += $Matches[1] }
            }
        }
    }
    $runtime = $null
    $diagnostics = @()
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if ($candidate -like '*\WindowsApps\*' -or [IO.Path]::GetFileName($candidate) -ieq 'py.exe') { continue }
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        $prefix = @()
        if ([IO.Path]::GetFileName($candidate) -ieq 'py.exe') { $prefix = @('-3') }
        try {
            $saved = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            $raw = & $candidate @prefix -B -c $probe $root 2>&1
            $code = $LASTEXITCODE
            $ErrorActionPreference = $saved
            if ($code -eq 0) { $runtime = ($raw | Out-String | ConvertFrom-Json); break }
            $diagnostics += "$candidate : $($raw | Out-String)"
        } catch { $ErrorActionPreference = 'Stop'; $diagnostics += "$candidate : $($_.Exception.Message)" }
    }
    if (-not $runtime) {
        throw ("未找到满足 studio/requirements.txt 的 Python 3.11+。未执行安装。可用 -Python 指定现有 python.exe。`n" + ($diagnostics -join "`n"))
    }
    $chosen = $null
    $reuse = $false
    $firstFree = $null
    foreach ($number in $Port..($Port+20)) {
        if (Test-Free $number) {
            if ($null -eq $firstFree) { $firstFree = $number }
            continue
        }
        $ready = Get-Ready $number
        if ($ready -and $ready.ok -eq $true -and $ready.app -ceq 'OmniAgent Studio' -and
            $ready.instance -ceq $runtime.instance -and $ready.version -eq '0.6.0') {
            $chosen = $number; $reuse = $true; break
        }
    }
    if ($null -eq $chosen) { $chosen = $firstFree }
    if ($null -eq $chosen) { throw "端口 $Port 至 $($Port+20) 都被占用。没有停止任何服务，请用 -Port 指定其他端口。" }
    $url = "http://127.0.0.1:$chosen/"
    if ($PlanOnly) {
        [ordered]@{root=$root;python=$runtime.python;port=$chosen;reuse=$reuse;instance=$runtime.instance;url=$url;noBrowser=[bool]$NoBrowser} | ConvertTo-Json -Compress
        exit 0
    }
    Write-Host "OmniAgent 工作台：$url"
    Write-Host "项目：$root"
    if ($reuse) {
        Write-Host '已核对 app、版本与项目 instance，复用已有实例。请在原启动终端按 Ctrl+C 停止。'
        if (-not $NoBrowser) { Start-Process $url }
        exit 0
    }
    Write-Host "使用 Python：$($runtime.python)"
    Write-Host '保持此终端开启，按 Ctrl+C 停止。示例文件缺省时可自行导入 PDF。'
    $arguments = @('-B','-m','studio','--port',"$chosen")
    if (-not $NoBrowser) { $arguments += '--open' }
    Push-Location -LiteralPath $root
    try { & $runtime.python @arguments; $serverExit = $LASTEXITCODE } finally { Pop-Location }
    if ($serverExit -ne 0) { throw "工作台启动或运行失败（退出码 $serverExit）。端口可能刚被占用；请重试或用 -Port 指定端口。" }
    exit 0
} catch {
    Write-Host ("启动失败：" + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
