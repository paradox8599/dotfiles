# Dotfiles

个人配置文件，集中放在 `~/.dotfiles` 统一管理，可通过软链接或独立副本安装到各应用的配置位置。

## 目录结构

每个应用独占一个目录，包含：

- `README.md`：只介绍应用及其专属配置，如依赖、功能、本机设置和首次启动所需动作。通用安装步骤和命令用法统一见下方[使用](#使用)。
- `manifest`：声明文件映射及随应用执行的脚本。
- `.gitignore`：排除本应用的运行数据、缓存和本机专用配置。

### 清单格式

段头 `[files]`、`[setup]`、`[clean]` 及对应的可选 `.windows` 段头须独占一行，前后可有空白。空行和以 `#` 开头的行（允许前导空白）会被忽略。条目须位于已知段内，没有脚本的应用只需写 `[files]`。

- `[files]` 每行两列，以空白分隔：相对于应用目录的现有文件或目录，以及绝对目标路径。`~/` 开头的目标展开为 `$HOME/`。
- `[setup]`、`[clean]` 每行一个相对于应用目录的路径，须指向可执行的普通文件。

macOS/Linux 路径中的空格可用 `\` 转义，条目不能用反斜杠续行。源路径必须为相对路径，不能含 `..` 路径段。

macOS/Linux 忽略 `[files.windows]`、`[setup.windows]`、`[clean.windows]` 的内容。Windows 分别选择每个段：有对应 `.windows` 段时整段替代（空段也会覆盖），没有时使用通用段。Windows 目标路径支持 `/`、`\`、`~/`（展开为 `$env:USERPROFILE`）和 `%VAR%`（变量未定义时报错）。目标须包含盘符和根分隔符（如 `C:\`），或为完整 UNC 路径（如 `\\server\share\config.toml`）。清单里直接写出的空格可用 `\ ` 转义；环境变量展开产生的空格无需转义。

## 使用

```sh
git clone git@github.com:paradox8599/dotfiles.git ~/.dotfiles
~/.dotfiles/dotlink link tmux zsh
```

`dotlink` 可从任意目录运行，一次可指定一个或多个应用，应用名可带末尾 `/`，用 `-h` 或 `--help` 查看用法。每次预检所有指定应用的清单及其文件与脚本路径；`link`、`copy`、`unlink` 还检查目标冲突、目标状态及所需的父目录权限。预检失败时不改动目标，也不运行脚本。

- `dotlink link <应用名>...` 创建链接，跳过已有的正确链接；文件操作全部完成后执行 `[setup]` 脚本。
- `dotlink copy <应用名>...` 创建保留权限和属性的独立副本，全部完成后执行 `[setup]` 脚本。任一目标已存在（包括悬空软链接）时，预检失败。
- `dotlink unlink <应用名>...` 将正确链接替换为保留权限和属性的独立副本，跳过不存在的目标；不执行脚本。
- `dotlink setup <应用名>...` 只执行 `[setup]` 脚本，不改动 `[files]` 的目标。应用没有 `[setup]` 脚本时，预检通过后直接成功返回。
- `dotlink clean <应用名>...` 只执行 `[clean]` 脚本，不改动 `[files]` 的目标。

脚本按应用参数及段内条目的顺序直接执行，重复指定同一应用不会重复运行同一脚本。脚本可读取 `DOTLINK_MODE`（实际使用的子命令：`link`、`copy`、`setup` 或 `clean`）、`DOTLINK_APP`（应用名）、`DOTLINK_APP_DIR`（应用目录）和 `DOTLINK_REPO`（仓库目录）。脚本返回非零时，`dotlink` 报错并停止，不回滚已完成的操作。

在 macOS 上，`copy` 和 `unlink` 复制目录时会跳过套接字文件。

### Windows

在 Windows PowerShell 5.1 或 PowerShell 7+ 中，从仓库目录运行：

```powershell
.\dotlink.ps1 link herdr lazygit
.\dotlink.ps1 --help
```

五个子命令与上方的操作顺序相同。`link` 为目录创建 Junction，无需管理员权限或开发者模式；Junction 的源目录须位于本地卷。文件使用 SymbolicLink，权限不足时可开启 Windows 开发者模式，或改用 `.\dotlink.ps1 copy`。`unlink` 会将指向源的 SymbolicLink 或 Junction 替换为独立副本，保留源文件和目录。

Windows 脚本可使用 `.ps1`、`.cmd`、`.bat`、`.exe` 或 `.com`，也可在 `PATH` 有 `sh.exe` 时运行 `.sh`。脚本读取相同的 `DOTLINK_*` 环境变量，退出码非零时停止。

## 迁移已有配置

`dotlink link` 和 `dotlink copy` 的文件操作不会移动、删除或覆盖已有目标。若目标位置已有需要替换的配置，先手动备份或迁移到本仓库，腾出目标路径后再安装。应用脚本对本机配置的调整见各应用说明。

## 不在仓库里的内容

密钥、私人配置、仅适用于本机的路径和运行数据都留在本机，不提交。

## 应用列表

| 应用 | 说明 |
| --- | --- |
| [tmux](tmux/README.md) | 状态栏、窗格快捷键和插件配置 |
| [herdr](herdr/README.md) | 界面、主题和窗格快捷键 |
| [zsh](zsh/README.md) | 共享 shell 配置、补全、快捷键和 zimfw 模块 |
| [pwsh](pwsh/README.md) | Windows 上 PowerShell 7 的共享配置、别名、函数和提示符初始化 |
| [starship](starship/README.md) | `asoul` 配色的分段式 shell 提示符 |
| [lazygit](lazygit/README.md) | Git 终端界面的配色 |
| [wezterm](wezterm/README.md) | 终端字体、配色和可选背景图 |
| [karabiner](karabiner/README.md) | macOS 的 Caps Lock 与 F3 键位映射 |
| [skills](skills/README.md) | 供各代理共享的技能 |
| [antigravity](antigravity/README.md) | Antigravity CLI 的自定义快捷键 |
| [agy-powerline](agy-powerline/README.md) | Antigravity CLI 的状态栏主题、分隔符和组件 |
| [billion-context](billion-context/README.md) | 上下文压缩参数、模型上下文上限和上游代理 |
