# Herdr 配置

macOS/Linux 使用 [`config.toml`](config.toml)，对应 `~/.config/herdr/config.toml`；原生 Windows 使用 [`config.windows.toml`](config.windows.toml)，对应 `%APPDATA%\herdr\config.toml`。两份配置的界面、通知、侧边栏、Catppuccin 主题和基础快捷键相同，均以 `Ctrl+a` 为前缀。

## macOS/Linux 快捷键依赖

- `Ctrl+h/j/k/l` 用于在 Herdr 窗格和 Neovim 分屏之间移动焦点，依赖 Neovim 的 `smart-splits.nvim` 和 `jq`。在 Neovim 中配置对应的移动快捷键后，将命令中的路径换为包含 `herdr-plugin.toml` 的本机插件目录。
- `Ctrl+a` 后按 `m` 可从当前工作区的其他标签页中选择目标，将当前窗格移过去。此快捷键依赖 `jq` 和 `fzf`。

```sh
herdr plugin link /path/to/smart-splits.nvim
# 如果 Herdr 已在运行，重载配置：
herdr server reload-config
```

## 原生 Windows 快捷键差异

- 不启用 `smart-splits.nvim` 的 Herdr 插件动作。窗格内直接按 `Ctrl+h/j/k/l` 时，按键透传给 Neovim，可由 Neovim 的分屏映射处理。
- `Ctrl+a` 后按 `a` 打开临时浮动 PowerShell，退出 PowerShell 即关闭浮窗。需要 `PATH` 中有 PowerShell 7（`pwsh.exe`）。
- `Ctrl+a` 后按 `m` 可从当前工作区的其他标签页中选择目标，将当前窗格移过去。需要 `PATH` 中有 `pwsh.exe` 和 `fzf.exe`；通过 PowerShell 的 `ConvertFrom-Json` 读取标签页，无需 `jq`。

## 本机文件

会话快照、日志、socket 等运行数据、临时文件和含本机路径的 `plugins.json` 都留在本机。
