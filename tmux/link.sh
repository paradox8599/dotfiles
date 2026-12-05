#!/bin/sh
set -eu

source=$(CDPATH= cd -P "$(dirname -- "$0")/config" && pwd -P)
target="${HOME:?}/.config/tmux"

if [ -L "$target" ] && [ "$target" -ef "$source" ]; then
    printf '跳过：%s 已指向 %s\n' "$target" "$source"
    exit 0
fi

if [ -e "$target" ] || [ -L "$target" ]; then
    printf '无法创建链接：%s 已存在且不是指向 %s 的软链接。\n' "$target" "$source" >&2
    exit 1
fi

mkdir -p "${target%/*}"
ln -sn "$source" "$target"
