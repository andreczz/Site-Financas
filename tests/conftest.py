import pytest
from django.core.management import call_command


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """Cria a tabela de cache no banco de testes (usada pelo limite de tentativas)."""
    with django_db_blocker.unblock():
        call_command("createcachetable", verbosity=0)
