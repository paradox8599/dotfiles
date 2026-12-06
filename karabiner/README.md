# Karabiner-Elements 配置

Karabiner-Elements 用于在 macOS 上重映射键位。[`karabiner.json`](karabiner.json) 的默认配置包含两条映射：

- 单按 `Caps Lock` 发送 `Esc`，与其他键组合时充当左 `Control`。
- 在功能键映射中，将 `F3` 映射为 `Caps Lock`。

通过 Karabiner GUI 保存修改时，`~/.config/karabiner/karabiner.json` 的软链接可能被替换为普通文件。若要继续共用同一份配置，直接编辑仓库中的 `karabiner.json`。
