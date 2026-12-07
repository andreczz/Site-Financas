import os

from django.core.wsgi import get_wsgi_application

# O servidor publicado usa produção por padrão: esquecer a variável nunca liga o modo de depuração.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_wsgi_application()
