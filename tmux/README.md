# tmux

本机配置目录为 `~/.config/tmux/`，其中 [`tmux.conf`](tmux.conf) 设置状态栏主题、窗格快捷键和插件，[`floating-pane.sh`](floating-pane.sh) 用于切换浮动窗格。浮动窗格快捷键 `prefix + a` 需要 tmux 3.8 或更高版本；此配置的 `prefix` 为 `Ctrl-a`。

## 插件

首次启动时会自动下载 [TPM](https://github.com/tmux-plugins/tpm) 并安装插件，需要 Git、Bash 和网络。插件位于 `~/.config/tmux/plugins`。在配置中新增插件后，按 `prefix + I`（大写 I）安装。
