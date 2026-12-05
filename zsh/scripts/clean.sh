#!/bin/sh
set -eu

zshrc=${HOME:?}/.zshrc
[ -e "$zshrc" ] || exit 0
if [ ! -f "$zshrc" ]; then
    printf 'zsh：%s 不是普通文件。\n' "$zshrc" >&2
    exit 1
fi

matcher=$(dirname "$0")/shared-source.awk
found=$(LC_ALL=C awk -f "$matcher" "$zshrc")
[ -n "$found" ] || exit 0

last_byte=$(tail -c 1 "$zshrc")
unterminated=0
if [ -n "$last_byte" ]; then unterminated=1; fi
stage=$HOME/.dotlink-zshrc.$$
(umask 077; mkdir "$stage")
trap 'rm -f "$stage/zshrc"; rmdir "$stage"' 0
trap 'exit 1' HUP INT TERM

LC_ALL=C awk -v clean=1 -v unterminated="$unterminated" -f "$matcher" "$zshrc" > "$stage/zshrc"
# 写回原文件，保留权限；若 .zshrc 是软链接，写入其指向的文件。
cat "$stage/zshrc" > "$zshrc"
