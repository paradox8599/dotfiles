# tmux

管理 tmux 状态栏主题、窗格快捷键和插件。浮动窗格快捷键 `prefix + a` 需要 tmux 3.8 或更高版本；此配置的 `prefix` 为 `Ctrl-a`。

## 安装

1. 安装 tmux。若已有 `~/.config/tmux`，先手动备份或迁移其中的配置，再腾出该路径；脚本不会覆盖现有配置。
2. 运行 `~/.dotfiles/dotlink link tmux`，按 [`links`](links) 将 `~/.config/tmux` 链接到 `~/.dotfiles/tmux/config`。
3. 启动 tmux。首次启动时会自动下载 [TPM](https://github.com/tmux-plugins/tpm) 并安装插件（需要 Git、Bash 和网络），插件位于 `~/.config/tmux/plugins`。之后在配置里新增插件时，按 `prefix + I`（大写 I）安装。

## 解除链接

运行 `~/.dotfiles/dotlink unlink tmux`，将正确的 `~/.config/tmux` 软链接替换为配置目录的独立副本。macOS 复制目录时会跳过 socket 文件。
