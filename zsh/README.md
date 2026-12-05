# zsh

管理共享的 Zsh 配置，包括补全、提示符、快捷键、别名和 zimfw 模块。

## 本机设置

`~/.zshrc` 留在本机，用于保存本机设置。在文件开头加入以下内容，然后新开一个 Zsh 会话：

```zsh
if [[ -r "$HOME/.zshrc.shared" ]]; then
  source "$HOME/.zshrc.shared"
fi
```

代理端口默认是 `7890`，可在 `~/.zshrc` 中设置 `PROXY_PORT` 覆盖，例如 `PROXY_PORT=1234`。

## 依赖

首次加载共享配置时会自动下载 zimfw 并安装模块，需要 Git、`curl` 或 `wget` 以及网络。插件和缓存默认保存在 `~/.zim`。

`fzf`、`eza`、`zoxide`、`direnv`、`starship`、`mise`、`nvim` 等工具按需安装。共享配置只在命令存在时才初始化对应工具；未安装 `starship` 时使用 zimfw 自带的 asciiship 提示符，未安装 `nvim` 时不覆盖 `vim` 并以 `vim` 作为 `EDITOR`。
