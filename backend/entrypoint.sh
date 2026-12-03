#!/bin/sh
# The API container prepares the database and static files; the worker just starts.
set -e
if [ "$1" = "gunicorn" ]; then
  python manage.py migrate --noinput
  python manage.py collectstatic --noinput -v0
fi
exec "$@"
