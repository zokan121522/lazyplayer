#!/usr/bin/env bash
# prevent-ssd-sleep.sh — Keeps the USB SSD awake while Colima is running
#
# macOS puts external USB disks to sleep after ~10 minutes of inactivity.
# This breaks Colima's virtiofs mount, causing "Bad file descriptor" errors.
#
# This script periodically touches a hidden file on the SSD to prevent sleep.
# It should only run while Colima is active (check via the launchd agent).
#
# Usage:
#   ./prevent-ssd-sleep.sh          # manual (foreground)
#   ./prevent-ssd-sleep.sh --daemon # background daemon mode

set -euo pipefail

SSD_PATH="/Volumes/SSD"
KEEPALIVE_FILE="${SSD_PATH}/.lazyplayer-keepalive"
INTERVAL=120  # touch every 2 minutes (disk sleeps after 10 min)
LOG_FILE="/tmp/ssd-keepalive.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

# Only run if Colima is running
if ! colima status &>/dev/null 2>&1; then
    log "Colima not running — exiting"
    exit 0
fi

if [[ "${1:-}" == "--daemon" ]]; then
    log "Starting SSD keepalive daemon (interval: ${INTERVAL}s)"

    while true; do
        # Verify SSD is still mounted
        if [[ ! -d "$SSD_PATH" ]]; then
            log "SSD not mounted — sleeping 60s before retry"
            sleep 60
            continue
        fi

        # Verify Colima is still running
        if ! colima status &>/dev/null 2>&1; then
            log "Colima stopped — exiting keepalive daemon"
            exit 0
        fi

        # Touch keepalive file (updates access time, prevents disk sleep)
        touch "$KEEPALIVE_FILE" 2>/dev/null || true

        sleep "$INTERVAL"
    done
else
    # One-shot: just touch the file
    if [[ -d "$SSD_PATH" ]]; then
        touch "$KEEPALIVE_FILE" 2>/dev/null
        log "Keepalive touched"
    fi
fi
