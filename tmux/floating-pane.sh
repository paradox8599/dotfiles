#!/bin/sh
set -eu
socket=$1 window=$2
tm() { tmux -S "$socket" "$@"; }

float=$(tm show-options -wqv -t "$window" @scratch_pane)
active=$(tm display -p -t "$window" '#{pane_id}')
if [ -z "$float" ] || [ "$(tm display -p -t "$float" '#{window_id}:#{pane_floating_flag}')" != "$window:1" ]; then
    float=$(tm new-pane -P -F '#{pane_id}' -t "$active" -c '#{pane_current_path}' \
        -x 94% -y 94% -X 3% -Y 3%)
    # Target the owning window explicitly: it may be in the background on exit.
    alone="#{&&:#{==:#{pane_id},$float},#{&&:#{==:#{window_panes},1},#{pane_floating_flag}}}"
    tm set -w -t "$window" @scratch_pane "$float" \; set -wu -t "$window" @scratch_hidden \; \
        set-hook -w -t "$window" 'window-layout-changed[80]' \
        "if-shell -F -t $window '$alone' { join-pane -s $float -t $float ; set -wu -t $window @scratch_hidden }" \; \
        set-hook -w -t "$window" 'window-resized[80]' \
        "if-shell -F -t $window '#{@scratch_hidden}' { move-pane -t $float -X 100% }"
elif [ "$active" = "$float" ]; then
    # Keep the pane in this window while the ordinary splits remain visible.
    tm last-pane -t "$window" \; move-pane -t "$float" -X 100% \; set -w -t "$window" @scratch_hidden 1
else
    tm set -wu -t "$window" @scratch_hidden \; move-pane -t "$float" -P centre \; select-pane -t "$float"
fi
