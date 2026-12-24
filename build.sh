#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input

# Optional: seed the 27 catalogue products on a fresh DB when explicitly enabled.
if [ "${AUTO_SEED_PRODUCTS:-false}" = "true" ]; then
  python manage.py seed_products
fi

# Optional: create an initial Django Admin superuser non-interactively if env vars are provided.
if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ] && [ -n "${DJANGO_SUPERUSER_EMAIL:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  python manage.py createsuperuser --noinput || true
fi
