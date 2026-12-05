# Dotfiles

个人配置文件，集中放在 `~/.dotfiles` 统一管理，可通过软链接或独立副本安装到各应用的配置位置。

## 目录结构

每个应用独占一个目录，包含：

- `README.md`：只介绍应用及其专属配置，如依赖、功能、本机设置和首次启动所需动作。通用安装步骤和命令用法统一见下方[使用](#使用)。
- `links`：源与目标的映射清单，每行两列，写相对于应用目录的源路径和绝对目标路径
- `.gitignore`：排除本应用的运行数据、缓存和本机专用配置

清单忽略空行和 `#` 开头的注释。两列以空白分隔，路径中的空格可用 `\` 转义；目标以 `~/` 开头时展开为 `$HOME/`。

## 使用

```sh
git clone git@github.com:paradox8599/dotfiles.git ~/.dotfiles
~/.dotfiles/dotlink link tmux zsh
```

`dotlink` 可从任意目录运行，一次可指定一个或多个应用，应用名可带末尾 `/`，用 `-h` 或 `--help` 查看用法。每次先检查所有指定应用的清单和目标，任一项检查失败时不改动任何目标。

- `dotlink link <应用名>...` 创建链接，跳过已有的正确链接。
- `dotlink copy <应用名>...` 在目标位置创建保留权限和属性的独立副本；任一目标已存在（包括悬空软链接）时，预检失败。例：`~/.dotfiles/dotlink copy tmux zsh`。
- `dotlink unlink <应用名>...` 将正确链接替换为保留权限和属性的独立副本，跳过不存在的目标。例如：`~/.dotfiles/dotlink unlink tmux zsh`。

在 macOS 上，`copy` 和 `unlink` 复制目录时会跳过套接字文件。

## 迁移已有配置

`dotlink link` 和 `dotlink copy` 都不会移动、删除或覆盖已有配置。若目标位置已有需要替换的配置，先手动备份或迁移到本仓库，腾出目标路径后再安装。

## 不在仓库里的内容

密钥、私人配置、仅适用于本机的路径和运行数据都留在本机，不提交。

## 应用列表

| 应用 | 说明 |
| --- | --- |
| [tmux](tmux/README.md) | 状态栏、窗格快捷键和插件配置 |
| [zsh](zsh/README.md) | 共享 shell 配置、补全、快捷键和 zimfw 模块 |
| [skills](skills/README.md) | 供各代理共享的技能 |
