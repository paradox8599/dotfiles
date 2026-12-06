# PowerShell 7

在 Windows 的 PowerShell 7 中共享 PSReadLine 快捷键、环境变量、别名和常用函数。经 Windows OpenSSH 登录时，将缺少的用户级 `PATH` 项追加到当前会话。

## 本机设置

安装和清理脚本应从 PowerShell 7 运行。脚本读取 `$PROFILE.CurrentUserCurrentHost`，适配标准目录和 OneDrive 重定向的 Documents。该配置文件留在本机，用于保存机器专属路径、工具和其他设置。若配置尚未引入共享文件，安装脚本会创建父目录和配置文件，或在已有配置末尾追加：

```powershell
if (Test-Path "$HOME\.config\powershell\profile.shared.ps1") { . "$HOME\.config\powershell\profile.shared.ps1" }
```

新开 PowerShell 7 会话即可加载共享配置。清理脚本会移除该配置中引入 `profile.shared.ps1` 的代码，保留注释和其他本机设置。

`ff`、`o`、`oo`、`a` 和 `aa` 使用 `127.0.0.1:7897` 作为默认 HTTP/HTTPS 代理。可在本机 `$PROFILE` 中设置 `$env:PROXY_PORT = '1234'` 覆盖端口；`ffoff` 清除当前会话的两个代理环境变量。

## 可选依赖

- PSReadLine 和 Get-ChildItemColor 用于快捷键和彩色目录列表。
- Starship、Rustup、zoxide 和 mise 用于提示符、补全、目录跳转和工具版本管理。
- Neovim、tmux、Scoop、`scoop-search`、`ls.exe`、`rm.exe`、`cp.exe`、Lazygit、Lazydocker、yt-dlp、`docker-compose`、gsudo、Python、mitmproxy、cloudflared、Yazi、OpenCode 和 Antigravity 按需安装，对应的别名和函数只在其依赖可用时启用；`mitm` 还需要 `sudo`。
