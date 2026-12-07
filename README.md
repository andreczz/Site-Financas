# Site-Financas

Implementação do projeto do site/app de suporte financeiro: controle de faturas de cartão de crédito, pensado para celular.

## Estado atual

**Etapa 1 — núcleo de regras (concluída).** Python puro, com testes automáticos:

| Arquivo | O que faz |
|---|---|
| `nucleo/dinheiro.py` | Converte e formata valores; tudo em centavos inteiros |
| `nucleo/interpretador.py` | Entende textos como `Uber 27,90`, `videogame 600 em 3x`, `mercado 150 ontem @nubank` |
| `nucleo/categorias.py` | Categoriza por palavras-chave |
| `nucleo/ciclos.py` | Decide em qual fatura a compra cai; sinaliza compras no dia do fechamento |
| `nucleo/parcelas.py` | Divide parcelas sem perder centavos e distribui pelas faturas futuras |

## Como rodar os testes

```bash
python3 -m pip install pytest
python3 -m pytest
```

## Próximas etapas (v1)

2. Projeto Django + PostgreSQL com configurações seguras
3. Contas: e-mail e senha, Google, 2FA e chaves de acesso (passkeys)
4. Cartões (com apelido) e lançamentos
5. Tela de registro rápido e resumo da fatura
6. Metas e alertas, correções e estornos
7. Publicação gratuita para testes
