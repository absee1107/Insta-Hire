#!/usr/bin/env bash
set -euo pipefail

DATA_DIR="${DATA_DIR:-./data}"
DB_PATH="${DB_PATH:-${DATA_DIR}/jobpilot.db}"
BACKUP_DIR="${DATA_DIR}/backups"
DATE_TAG="$(date +%Y%m%d_%H%M%S)"
TARGET="${BACKUP_DIR}/jobpilot_${DATE_TAG}.db"

mkdir -p "${BACKUP_DIR}"

if [ ! -f "${DB_PATH}" ]; then
  echo "Database not found at ${DB_PATH}; skipping backup."
  exit 0
fi

python - "${DB_PATH}" "${TARGET}" <<'PY'
import sqlite3
import sys

src_path, dst_path = sys.argv[1], sys.argv[2]
with sqlite3.connect(src_path) as src, sqlite3.connect(dst_path) as dst:
    src.backup(dst)
with sqlite3.connect(dst_path) as check_conn:
    result = check_conn.execute("PRAGMA integrity_check;").fetchone()
    if not result or result[0] != "ok":
        raise SystemExit(f"Backup integrity_check failed: {result}")
print(f"Backup verified: {dst_path}")
PY

# Retain latest 14 backups
ls -1t "${BACKUP_DIR}"/jobpilot_*.db 2>/dev/null | tail -n +15 | xargs -r rm -f
