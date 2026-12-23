#!/usr/bin/env bash
set -euo pipefail

python manage.py migrate --noinput
if [[ "${YEMNAK_BACKFILL_THUMBNAILS:-0}" == "1" ]]; then
    python manage.py generate_service_thumbnails --limit 20 || echo "Thumbnail backfill failed; original images remain available."
fi
exec python -m gunicorn Yemnak.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 4 --timeout 120
