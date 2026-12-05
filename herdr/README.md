# Herdr 配置

[`config.toml`](config.toml) 对应 `~/.config/herdr/config.toml`，设置底部标签栏、侧边栏和 Catppuccin 主题，并以 `Ctrl+a` 作为分屏、切换标签页和打开浮动 shell 等操作的前缀。

## 快捷键依赖

- `Ctrl+h/j/k/l` 用于在 Herdr 窗格和 Neovim 分屏之间移动焦点，依赖 Neovim 的 `smart-splits.nvim` 和 `jq`。在 Neovim 中配置对应的移动快捷键后，将命令中的路径换为包含 `herdr-plugin.toml` 的本机插件目录。
- `Ctrl+a` 后按 `m` 可从当前工作区的其他标签页中选择目标，将当前窗格移过去。此快捷键依赖 `jq` 和 `fzf`。

```sh
herdr plugin link /path/to/smart-splits.nvim
# 如果 Herdr 已在运行，重载配置：
herdr server reload-config
```

## 本机文件

会话快照、日志、socket 等运行数据、临时文件和含本机路径的 `plugins.json` 都留在本机。仓库只管理 `config.toml` 这一份应用配置。
