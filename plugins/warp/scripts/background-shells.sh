#!/bin/bash
# Turns the background terminals in Codex's Stop input into Warp's background_shells list.
#
# Usage:
#   source "$SCRIPT_DIR/build-payload.sh"
#   source "$SCRIPT_DIR/background-shells.sh"
#   background_shells "$TERMINALS"    # TERMINALS is [{command, os_pid}]

# A shell that listens on a port is most likely a service meant to stay up.
background_shells() {
    local services
    services=$({
        lsof -nP -iTCP -sTCP:LISTEN -t | sed 's/^/listen /'
        ps -axo pid=,ppid= | sed 's/^/process /'
    } | awk '
        $1 == "listen" { listening[$2] }
        $1 == "process" { parent[$2] = $3 }
        END {
            for (pid in listening)
                for (p = pid; p + 0 > 1; p = parent[p]) print p
        }')
    echo "$1" | jq -c --arg services "$services" \
        '($services | split("\n")) as $pids | map({command, is_service: (.os_pid | tostring | IN($pids[]))})'
}

running_terminals() {
    local pid running=""
    for pid in $(echo "$1" | jq -r '.[].os_pid'); do
        kill -0 "$pid" 2>/dev/null && running="$running $pid"
    done
    echo "$1" | jq -c --arg running "$running" \
        '($running | split(" ")) as $pids | map(select(.os_pid | tostring | IN($pids[])))'
}

# Codex runs no hook when a background terminal exits, so report the list again each time one does.
# Warp does not know this event name: it updates the list without touching the status.
watch_background_shells() {
    local input="$1" terminals="$2" codex_pid="$3" watcher_file="$4" watcher pid pids
    while [ "$terminals" != "[]" ]; do
        pids=$(echo "$terminals" | jq -r '.[].os_pid')
        while true; do
            sleep 1
            # guard: a shell can outlive Codex, and by then the pane may belong to another agent.
            kill -0 "$codex_pid" 2>/dev/null || return 0
            read -r watcher < "$watcher_file"
            [ "$watcher" = "$$" ] || return 0
            for pid in $pids; do
                kill -0 "$pid" 2>/dev/null || break 2
            done
        done
        terminals=$(running_terminals "$terminals")
        "$SCRIPT_DIR/warp-notify.sh" "warp://cli-agent" \
            "$(build_payload "$input" "background_shells_changed" \
                --argjson background_shells "$(background_shells "$terminals")")" "$codex_pid"
    done
}
