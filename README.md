# Dotfiles

个人配置文件，集中放在 `~/.dotfiles` 统一管理，通过软链接接入各应用的实际配置位置。

## 目录结构

每个应用独占一个目录，包含：

- `README.md`：配置用途、所需依赖和链接位置
- `links`：链接清单，每行两列，写相对于应用目录的源路径和绝对目标路径
- `.gitignore`：排除本应用的运行数据、缓存和本机专用配置

清单忽略空行和 `#` 开头的注释。两列以空白分隔，路径中的空格可用 `\` 转义；目标以 `~/` 开头时展开为 `$HOME/`。

## 使用

```sh
git clone git@github.com:paradox8599/dotfiles.git ~/.dotfiles
~/.dotfiles/dotlink link tmux zsh
```

`dotlink` 可从任意目录运行，一次可指定一个或多个应用，应用名可带末尾 `/`，用 `-h` 或 `--help` 查看用法。每次先检查所有指定应用的清单和目标，任一项检查失败时不改动任何目标。

- `dotlink link <应用名>...` 创建链接，跳过已有的正确链接。
- `dotlink unlink <应用名>...` 将正确链接替换为保留权限和属性的独立副本，跳过不存在的目标。例如：`~/.dotfiles/dotlink unlink tmux zsh`。

## 迁移已有配置

`dotlink link` 不会移动、删除或覆盖已有配置。如果目标位置已经有配置，先手动备份或迁移到本仓库，再运行 `dotlink link`。

## 不在仓库里的内容

密钥、私人配置、仅适用于本机的路径和运行数据都留在本机，不提交。

## 应用列表

| 应用 | 说明 |
| --- | --- |
| [tmux](tmux/README.md) | 状态栏、窗格快捷键和插件配置 |
| [zsh](zsh/README.md) | 共享 shell 配置、补全、快捷键和 zimfw 模块 |
| [skills](skills/README.md) | 全局共享的 agent skills |
