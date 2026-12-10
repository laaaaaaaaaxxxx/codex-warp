#!/bin/bash
# Hook script for Codex Stop event.
# Sends a structured Warp notification when Codex finishes a turn.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/should-use-structured.sh"

if ! should_use_structured; then
    exit 0
fi

source "$SCRIPT_DIR/build-payload.sh"
source "$SCRIPT_DIR/background-shells.sh"

INPUT=$(cat)

RESPONSE=$(echo "$INPUT" | jq -r '.last_assistant_message // empty' 2>/dev/null)
if [ -n "$RESPONSE" ] && [ ${#RESPONSE} -gt 200 ]; then
    RESPONSE="${RESPONSE:0:197}..."
fi

TRANSCRIPT_PATH=$(echo "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)

# A terminal without os_pid runs on another machine, where this hook cannot follow it.
TERMINALS=$(echo "$INPUT" | jq -c '[.background_terminals[] | select(.os_pid)]')

BODY=$(build_payload "$INPUT" "stop" \
    --arg response "$RESPONSE" \
    --arg transcript_path "$TRANSCRIPT_PATH" \
    --argjson background_shells "$(background_shells "$TERMINALS")")

"$SCRIPT_DIR/warp-notify.sh" "warp://cli-agent" "$BODY"

# The latest Stop owns the list: writing our PID here ends the watcher an earlier Stop left behind.
mkdir -p "$PLUGIN_DATA"
WATCHER_FILE="$PLUGIN_DATA/$(echo "$INPUT" | jq -r '.session_id').watcher"
echo "$$" > "$WATCHER_FILE"
# Codex starts each hook as the leader of its own process group.
CODEX_PID=$(ps -o ppid= -p "$(ps -o pgid= -p "$$" | tr -d ' ')" | tr -d ' ')
# guard: Codex waits for the hook's stdout and stderr to close, so the watcher must not hold them.
watch_background_shells "$INPUT" "$TERMINALS" "$CODEX_PID" "$WATCHER_FILE" </dev/null >/dev/null 2>&1 &
