#!/usr/bin/env bash
# colima-watchdog.sh — Detects broken virtiofs mount and auto-restarts Colima
#
# Problem: Colima uses virtiofs to mount host volumes. When the Mac sleeps
# or the USB SSD goes to sleep, virtiofs becomes stale ("Bad file descriptor")
# and Docker containers lose access to files.
#
# Solution: This script checks if /media inside the Colima VM is accessible.
# If not, it restarts Colima and the Docker containers.
#
# Usage:
#   ./colima-watchdog.sh          # manual run
#   ./colima-watchdog.sh --cron   # cron mode (silent unless action taken)
#
# Install as launchd agent for automatic monitoring (see README below).

set -euo pipefail

# --- Configuration ---
SSD_VOLUME="/Volumes/SSD"
SSD_DESCARGAS="${SSD_VOLUME}/SSD_descargas"
CHECK_PATH="${SSD_DESCARGAS}/Peliculas"
COMPOSE_DIR="/Volumes/SSD/MyApps/lazyplayer"
LOG_FILE="/tmp/colima-watchdog.log"
CRON_MODE=false

[[ "${1:-}" == "--cron" ]] && CRON_MODE=true

log() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
    echo "$msg" >> "$LOG_FILE"
    $CRON_MODE || echo "$msg"
}

# --- Health check ---
check_health() {
    # 1. Is the SSD mounted on the host?
    if [[ ! -d "$SSD_DESCARGAS" ]]; then
        log "WARN: SSD not mounted at ${SSD_DESCARGAS}"
        return 1
    fi

    # 2. Is Colima running?
    if ! colima status &>/dev/null; then
        log "WARN: Colima is not running"
        return 1
    fi

    # 3. Can we access files through virtiofs inside the VM?
    if ! colima ssh -- test -d "$CHECK_PATH" 2>/dev/null; then
        log "WARN: virtiofs mount broken — cannot access ${CHECK_PATH} inside VM"
        return 1
    fi

    # 4. Is the backend container healthy?
    local health
    health=$(docker inspect --format='{{.State.Health.Status}}' lazyplayer-backend 2>/dev/null || echo "missing")
    if [[ "$health" != "healthy" ]]; then
        log "WARN: backend container status: ${health}"
        return 1
    fi

    return 0
}

# --- Repair ---
repair() {
    log "ACTION: Starting repair..."

    # Restart Colima (this rebuilds the virtiofs mount)
    log "  Restarting Colima..."
    colima stop 2>>"$LOG_FILE"
    sleep 3
    colima start 2>>"$LOG_FILE"
    sleep 5

    # Wait for Docker socket
    local retries=0
    while ! docker info &>/dev/null 2>&1; do
        retries=$((retries + 1))
        if [[ $retries -ge 30 ]]; then
            log "ERROR: Docker socket not ready after 30s"
            return 1
        fi
        sleep 1
    done

    # Fix docker socket symlink if needed (Colima restart can move it)
    local colima_sock="${HOME}/.colima/default/docker.sock"
    local docker_sock="${HOME}/.docker/run/docker.sock"
    if [[ -S "$colima_sock" ]] && [[ ! -S "$docker_sock" ]]; then
        mkdir -p "$(dirname "$docker_sock")"
        ln -sf "$colima_sock" "$docker_sock"
        log "  Fixed docker socket symlink"
    fi

    # Restart Docker Compose services
    log "  Restarting Docker Compose services..."
    (cd "$COMPOSE_DIR" && docker compose up -d 2>>"$LOG_FILE")
    sleep 10

    # Verify repair
    if check_health; then
        log "ACTION: Repair successful ✓"
        return 0
    else
        log "ERROR: Repair failed — manual intervention needed"
        return 1
    fi
}

# --- Main ---
if check_health; then
    $CRON_MODE || log "OK: All systems healthy ✓"
    exit 0
else
    log " unhealthy — attempting auto-repair..."
    repair
    exit $?
fi
