# Windows OpenSSH 会话可能没有继承用户级 PATH；仅补齐缺失的项。
if ($IsWindows -and $env:SSH_CONNECTION) {
    $pathEntries = @(if ($env:Path) { $env:Path -split ';' })
    foreach ($entry in ([Environment]::GetEnvironmentVariable('Path', 'User') -split ';')) {
        if ($entry -and $entry -notin $pathEntries) { $pathEntries += $entry }
    }
    if ($pathEntries) { $env:Path = $pathEntries -join ';' }
}

if ((Get-Module -ListAvailable -Name PSReadLine) -and
    (Get-Command Set-PSReadLineKeyHandler -ErrorAction SilentlyContinue)) {
    Set-PSReadLineKeyHandler -Key ctrl+d -Function ViExit
}

$env:PYTHONIOENCODING = 'utf-8'

if (Get-Module -ListAvailable -Name Get-ChildItemColor) {
    Import-Module Get-ChildItemColor
    if (Get-Command Get-ChildItemColor -ErrorAction SilentlyContinue) {
        Set-Alias ls Get-ChildItemColor -Option AllScope
    }
}

if (Get-Command nvim -ErrorAction SilentlyContinue) {
    $env:EDITOR = 'nvim'
    Set-Alias vi nvim -Option AllScope
    Set-Alias vim nvim -Option AllScope
    function vic { nvim --clean @args }
}

$sharedAliases = @{
    so = 'scoop'
    sos = 'scoop-search'
    rm = 'rm.exe'
    cp = 'cp.exe'
    lg = 'lazygit.exe'
    ldk = 'lazydocker.exe'
    yt = 'yt-dlp'
    dkc = 'docker-compose'
}
foreach ($entry in $sharedAliases.GetEnumerator()) {
    if (Get-Command $entry.Value -ErrorAction SilentlyContinue) {
        Set-Alias $entry.Key $entry.Value -Option AllScope
    }
}

if (Get-Command tmux -ErrorAction SilentlyContinue) {
    function ta { tmux -u attach -t @args }

    function tn {
        if ($args.Count -gt 0 -and [string]$args[0]) {
            tmux -u new -s @args
            return
        }

        $sessionNames = tmux ls -F '#{session_name}' 2>$null
        $number = 1
        while ($sessionNames -contains [string]$number) {
            $number++
        }
        tmux -u new -s $number
    }

    function t {
        $sessionId = tmux ls -f '#{==:#{session_attached},0}' -F '#{session_id}' 2>$null |
            Select-Object -First 1

        if ($sessionId) {
            tmux attach -t $sessionId
            if ($LASTEXITCODE -eq 0) { return }
        }
        tmux
    }

    function tl { tmux ls 2>$null }
}

if ((Get-Command gsudo -ErrorAction SilentlyContinue) -and
    (Get-Command pwsh -ErrorAction SilentlyContinue)) {
    function nosudo {
        gsudo -i Medium pwsh -NoExit -Command 'if ((Get-Module -ListAvailable -Name PSReadLine) -and (Get-Command Set-PSReadLineOption -ErrorAction SilentlyContinue)) { Set-PSReadLineOption -HistorySavePath $env:APPDATA\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_medium_history.txt }'
    }
}

function ff {
    $port = if ($env:PROXY_PORT) { $env:PROXY_PORT } else { '7897' }
    $env:HTTP_PROXY = "http://127.0.0.1:$port"
    $env:HTTPS_PROXY = $env:HTTP_PROXY
}

function ffoff {
    $env:HTTP_PROXY = $null
    $env:HTTPS_PROXY = $null
}

if (Get-Command opencode -ErrorAction SilentlyContinue) {
    function o {
        ff
        opencode @args
    }
    function oo { o -c }
}

if (Get-Command agy -ErrorAction SilentlyContinue) {
    function a {
        ff
        agy
    }
    function aa {
        ff
        agy -c
    }
}

if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
    function gport {
        $connections = Get-NetTCPConnection -LocalPort $args -ErrorAction SilentlyContinue
        if ($connections) { Get-Process -Id $connections.OwningProcess }
    }
}

if (Get-Command mitmproxy -ErrorAction SilentlyContinue) {
    function mflow { mitmproxy -n --set console_mouse=false --showhost -r @args }
    if (Get-Command sudo -ErrorAction SilentlyContinue) {
        function mitm { sudo mitmproxy --mode=transparent --showhost --set console_mouse=false }
    }
}

if (Get-Command python -ErrorAction SilentlyContinue) {
    function http { python -m http.server @args }
    function venv { python -m venv @args }
}

function ns { Stop-Process -Name nvim, git -ErrorAction SilentlyContinue }

if (Get-Command ls.exe -ErrorAction SilentlyContinue) {
    function l { ls.exe @args }
    function ll { ls.exe -lsh @args }
    function la { ls.exe -lash @args }
}

if ($IsWindows -and (Get-Command netstat -ErrorAction SilentlyContinue)) {
    function psp { netstat -ano | Select-String -Pattern $args }
}

if (Get-Command cloudflared -ErrorAction SilentlyContinue) {
    function cfd { cloudflared @args }
}

if (Get-Command yazi -ErrorAction SilentlyContinue) {
    function y {
        $tmp = [IO.Path]::GetTempFileName()
        try {
            yazi @args "--cwd-file=$tmp"
            $cwd = Get-Content -LiteralPath $tmp -TotalCount 1
            if ($cwd -and $cwd -ne $PWD.Path -and (Test-Path -LiteralPath $cwd -PathType Container)) {
                Set-Location -LiteralPath $cwd
            }
        } finally {
            Remove-Item -LiteralPath $tmp
        }
    }
}

if (Get-Command starship -ErrorAction SilentlyContinue) {
    $starshipInit = starship init powershell | Out-String
    if ($starshipInit) { Invoke-Expression $starshipInit }
}
if (Get-Command rustup -ErrorAction SilentlyContinue) {
    $rustupInit = rustup completions powershell | Out-String
    if ($rustupInit) { Invoke-Expression $rustupInit }
}
if (Get-Command zoxide -ErrorAction SilentlyContinue) {
    $zoxideInit = zoxide init powershell | Out-String
    if ($zoxideInit) { Invoke-Expression $zoxideInit }
    function zrm { zoxide remove @args }
}
if (Get-Command mise -ErrorAction SilentlyContinue) {
    $miseInit = mise activate pwsh | Out-String
    if ($miseInit) { Invoke-Expression $miseInit }
}
