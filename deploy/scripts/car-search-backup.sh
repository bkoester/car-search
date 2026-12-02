#!/bin/bash
# Nightly car-search DB backup to S3, keeping 7 rolling day-of-week copies
# (car_search_Mon.db ... car_search_Sun.db — no lifecycle rules needed).
#
# Why this exists: listings are refetchable for free, but the vinaudit_reports
# table holds paid NMVTIS lookups — the one thing in this DB that costs money
# to recreate. The DB lives only on EBS otherwise.
#
# Uses sqlite's online-backup API (via python3 stdlib) rather than cp: the web
# container writes through WAL, and a plain file copy of a live WAL DB can be
# torn. The bucket is the journal bucket (instance role already has PutObject
# on all of it); car-search gets its own prefix.
set -euo pipefail

DB="/data/apps/car-search-data/car_search.db"
BUCKET="${CAR_SEARCH_BACKUP_BUCKET:?set CAR_SEARCH_BACKUP_BUCKET to the journal bucket}"
KEY="car-search-backups/car_search_$(date -u +%a).db"
SNAP=$(mktemp /tmp/car_search_backup.XXXXXX.db)
trap 'rm -f "$SNAP"' EXIT

[ -f "$DB" ] || { echo "no DB at $DB — nothing to back up"; exit 0; }

python3 - "$DB" "$SNAP" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close(); src.close()
PY

aws s3 cp --only-show-errors "$SNAP" "s3://$BUCKET/$KEY"
echo "backed up $(du -h "$SNAP" | cut -f1) to s3://$BUCKET/$KEY"
