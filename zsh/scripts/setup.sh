#!/bin/sh
set -eu

zshrc=${HOME:?}/.zshrc
source_line='[[ -f ~/.zshrc.shared ]] && source ~/.zshrc.shared'

if [ ! -e "$zshrc" ] && [ ! -L "$zshrc" ]; then
    (set -C; printf '%s\n' "$source_line" > "$zshrc")
    exit 0
fi
if [ ! -f "$zshrc" ]; then
    printf 'zsh：%s 不是普通文件。\n' "$zshrc" >&2
    exit 1
fi

matcher=$(dirname "$0")/shared-source.awk
found=$(LC_ALL=C awk -f "$matcher" "$zshrc")
[ -z "$found" ] || exit 0

last_byte=$(tail -c 1 "$zshrc")
if [ -n "$last_byte" ]; then
    printf '\n%s\n' "$source_line" >> "$zshrc"
else
    printf '%s\n' "$source_line" >> "$zshrc"
fi
