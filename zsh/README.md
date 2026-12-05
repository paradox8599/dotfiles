# zsh

管理共享的 Zsh 配置，包括补全、提示符、快捷键、别名和 zimfw 模块。`~/.zshrc` 留在本机，用于加载共享配置和保存本机设置。

## 安装

1. 安装 Zsh。首次启动时会自动下载 zimfw 并安装模块，需要 Git、`curl` 或 `wget` 以及网络。插件和缓存保存在 `~/.zim`。
2. 若已有 `~/.zshrc`，先备份并保留本机专用设置；若已有 `~/.zshrc.shared` 或 `~/.zimrc`，先备份或迁移，再腾出这两个路径。链接脚本不会覆盖已有配置。
3. 运行 `~/.dotfiles/dotlink link zsh`，按 [`links`](links) 建立以下链接：

   | 本机路径 | 仓库路径 |
   | --- | --- |
   | `~/.zshrc.shared` | `zsh/zshrc.shared` |
   | `~/.zimrc` | `zsh/zimrc` |

4. 在本机 `~/.zshrc` 开头加载共享配置，然后新开一个 Zsh 会话：

   ```zsh
   if [[ -r "$HOME/.zshrc.shared" ]]; then
     source "$HOME/.zshrc.shared"
   fi

   # PROXY_PORT=1234
   ```

   代理端口默认是 `7890`。取消示例的注释即可覆盖；也可以在加载共享配置之前设置。

`fzf`、`eza`、`zoxide`、`direnv`、`starship`、`mise`、`nvim` 等工具按需安装。共享配置只在命令存在时才初始化对应工具；未安装 `starship` 时使用 zimfw 自带的 asciiship 提示符，未安装 `nvim` 时不覆盖 `vim` 并以 `vim` 作为 `EDITOR`。

## 解除链接

运行 `~/.dotfiles/dotlink unlink zsh`，将正确的 `~/.zshrc.shared` 和 `~/.zimrc` 软链接替换为各自的独立文件副本。
