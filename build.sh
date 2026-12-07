#!/usr/bin/env bash
# Roda a cada publicação no Render: instala, prepara os arquivos estáticos e atualiza o banco.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py createcachetable
