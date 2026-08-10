#!/bin/bash
# backup_db.sh — Backup automático de la base de datos de LazyPlayer
#
# Hace un pg_dump del contenedor lazyplayer-db, lo comprime y lo guarda
# en backups/ con retención de 14 días. Ejecutado diariamente por launchd
# (com.lazyplayer.backup).
set -euo pipefail

BACKUP_DIR="/Volumes/SSD/MyApps/lazyplayer/backups"
RETENTION_DAYS=14
STAMP=$(date +%Y%m%d_%H%M%S)
FILE="${BACKUP_DIR}/lazyplayer_${STAMP}.sql.gz"

mkdir -p "$BACKUP_DIR"

# El contenedor debe estar levantado; si no, salimos con error (queda en .err)
docker exec lazyplayer-db pg_dump -U lazyplayer -d lazyplayer | gzip > "$FILE"

# Validar que el dump no está vacío (pg_dump nunca debe dar 0 bytes)
if [ ! -s "$FILE" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: backup vacio, se elimina" >&2
    rm -f "$FILE"
    exit 1
fi

# Retención: purgar backups de más de N días
find "$BACKUP_DIR" -name "lazyplayer_*.sql.gz" -mtime +"$RETENTION_DAYS" -delete

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Backup OK: $FILE ($(du -h "$FILE" | cut -f1))"
