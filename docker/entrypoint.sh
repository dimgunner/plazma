#!/usr/bin/env bash
set -euo pipefail

cd /app/backend
python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py seed_demo
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-2}"
