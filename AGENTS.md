# 仓库规则

- 每个应用独占一个目录，并包含：
  - `README.md`：只介绍应用及其专属配置，如依赖、功能、本机设置和首次启动所需动作。
  - `manifest`：`[files]` 每行写相对源路径和绝对目标路径（可用 `~/`）；可选的 `[setup]`、`[clean]` 每行写一个相对脚本路径，脚本须可执行。可用 `[files.windows]`、`[setup.windows]`、`[clean.windows]` 整段覆盖对应的 Windows 配置，macOS/Linux 忽略这些段。
  - `.gitignore`：排除本应用的运行数据、缓存和本机专用配置。
- 使用根目录的 `dotlink`（macOS/Linux）或 `.\dotlink.ps1 <子命令> <应用名>...`（Windows）管理配置。Windows 目录使用 Junction，文件使用 SymbolicLink。`link`、`copy` 完成文件操作后执行选定的 `setup` 段；`unlink` 将正确链接转为独立副本，不执行脚本；`setup`、`clean` 分别仅运行对应段。所有指定应用预检通过后才改动目标或运行脚本。通用用法和清单格式见[根目录 README.md](README.md)。
- 将已有配置的备份和迁移与日常安装分开。创建链接不得移动、删除或覆盖已有配置；直接复制只允许写入尚不存在的目标。
- 只提交可公开的配置；密钥、私人配置、仅适用于本机的路径和运行数据留在本机。
- 统一在 `main` 分支维护。
