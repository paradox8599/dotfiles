BEGIN {
    home = "\\$(HOME|\\{HOME\\})"
    shared = "/\\.zshrc\\.shared"
    path = "(~" shared "|" home shared "|\"" home shared "\"|\"" home "\"" shared ")"
    source_command = "^(source|\\.)[[:blank:]]+" path "([[:blank:];&|<>)]|$)"
    # 跳过常见的存在性检查，同时避开注释和引号中的命令分隔符。
    guard_text = "([^;&|#\"'\\\\]|\"([^\"\\\\]|\\\\.)*\"|'[^']*'|\\\\.)*"
    guard = "(\\[\\[" guard_text "\\]\\]|\\[" guard_text "\\]|test[[:blank:]]+" guard_text ")"
    guarded_command = "^" guard "[[:blank:]]*&&[[:blank:]]*"
    then_command = "^(if[[:blank:]]+" guard_text ";[[:blank:]]*)?then[[:blank:]]+"
}

function sources_shared(line) {
    sub(/^[[:blank:]]*/, "", line)
    if (line ~ /^#/) return 0
    sub(guarded_command, "", line)
    sub(then_command, "", line)
    return line ~ source_command
}

sources_shared($0) {
    found = 1
    next
}

clean {
    if (kept_line_number) print kept_line
    kept_line = $0
    kept_line_number = NR
}

END {
    if (!clean && found) print "yes"
    if (clean && kept_line_number) {
        printf "%s", kept_line
        if (kept_line_number != NR || !unterminated) printf "\n"
    }
}
