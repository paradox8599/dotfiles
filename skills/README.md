# skills

管理全局共享的 agent skills。链接映射：`skills/agents` → `~/.agents/skills`。

## 安装

1. 若已有 `~/.agents/skills` 实体目录，先手动备份并腾出原路径；若 `skills/agents` 尚不存在，也可将已有目录迁移到该位置。`~/.agents/.skill-lock.json` 留在本机原位置。
2. 运行 `~/.dotfiles/dotlink link skills`，按 [`links`](links) 建立软链接。
3. 使用日报/周报/月报 skill 时，在本机 `~/.zshenv` 中设置笔记仓库路径：`export WORK_NOTES_DIR="<笔记仓库路径>"`。

## 解除链接

运行 `~/.dotfiles/dotlink unlink skills`，将正确的 `~/.agents/skills` 软链接替换为独立目录副本。
