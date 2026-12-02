#!/usr/bin/env bash
# Backup diário do banco e dos arquivos privados.
# Rode na pasta do projeto (onde está o docker-compose.yml):
#   ./scripts/backup.sh
#
# Agende no cron do servidor (2h da manhã):
#   0 2 * * * cd /opt/gestao-download && ./scripts/backup.sh >> backups/backup.log 2>&1
#
# Retenção local: 30 dias. Copie a pasta backups/ para fora do servidor
# (Cloudflare R2, Backblaze B2 ou outro servidor) — backup no mesmo disco
# não protege contra perda da máquina.

set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p backups

STAMP="$(date +%Y%m%d-%H%M%S)"
DB_FILE="backups/db-$STAMP.sql.gz"
MEDIA_FILE="backups/private_media-$STAMP.tar.gz"

docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$DB_FILE"
docker compose exec -T web tar -czf - -C /app private_media media > "$MEDIA_FILE"

find backups -name 'db-*.sql.gz' -mtime +30 -delete
find backups -name 'private_media-*.tar.gz' -mtime +30 -delete

echo "[$(date -Is)] backup ok: $DB_FILE $MEDIA_FILE"
