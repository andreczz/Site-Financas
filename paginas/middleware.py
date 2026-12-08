"""Páginas do app (HTML) nunca ficam guardadas no navegador.

Sem isso, o Safari às vezes mostra uma versão antiga da página depois de uma
atualização do app, e dados financeiros podem ficar salvos no aparelho.
Arquivos de estilo e scripts não passam por aqui (o WhiteNoise os entrega antes)
e continuam guardados: o nome deles muda a cada versão.
"""

from django.utils.cache import add_never_cache_headers, patch_cache_control


class PaginasSemCache:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html") and not response.has_header("Cache-Control"):
            add_never_cache_headers(response)
            patch_cache_control(response, private=True, no_store=True)
        return response
