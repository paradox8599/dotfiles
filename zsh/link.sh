#!/bin/sh
set -eu

source_dir=$(CDPATH= cd -P "$(dirname -- "$0")" && pwd -P)
target_dir="${HOME:?}"

for name in zshrc.shared zimrc; do
    source="$source_dir/$name"
    target="$target_dir/.$name"

    if [ ! -f "$source" ]; then
        printf '无法创建链接：源文件 %s 不存在或不是普通文件。\n' "$source" >&2
        exit 1
    fi

    if [ -L "$target" ] && [ "$target" -ef "$source" ]; then
        continue
    fi

    if [ -e "$target" ] || [ -L "$target" ]; then
        printf '无法创建链接：%s 已存在且不是指向 %s 的软链接。\n' "$target" "$source" >&2
        exit 1
    fi
done

for name in zshrc.shared zimrc; do
    source="$source_dir/$name"
    target="$target_dir/.$name"

    if [ -L "$target" ] && [ "$target" -ef "$source" ]; then
        printf '跳过：%s 已指向 %s\n' "$target" "$source"
    else
        ln -sn "$source" "$target"
    fi
done
