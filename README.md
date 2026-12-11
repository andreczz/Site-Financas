# Site-Financas

Implementação do projeto do site/app de suporte financeiro: controle de faturas de cartão de crédito, pensado para celular.

## Estado atual

| Etapa | Situação |
|---|---|
| 1. Núcleo de regras | ✅ Concluída |
| 2. Base do site (Django + PostgreSQL, segurança) | ✅ Concluída |
| 3. Contas: e-mail e senha, Google, 2FA e passkeys | ✅ Concluída (Google e Apple aguardam credenciais) |
| 4. Cartões (com apelido) e lançamentos | ✅ Concluída (regras e dados; telas na etapa 5) |
| 5. Tela de registro rápido e resumo da fatura | ✅ Concluída |
| 5a. Novo visual (símbolo, cores, menu inferior, cartões desenhados) | ✅ Concluída |
| 5b. Personalizar cartão: banco, cor, textura, troca de datas, fechamento "X dias antes do vencimento" | ✅ Concluída |
| 5c. Início com resumos (widgets, fase A) | ✅ Concluída |
| 6. Metas e alertas, correções e estornos | ✅ Concluída |
| 7. Publicação gratuita para testes (Render + Neon + Brevo) | ✅ Concluída: no ar em site-financas-kned.onrender.com |
| 6a. Crédito de estorno e parcelas em andamento | ✅ Concluída |
| 8. Widgets fase B (editar o Início com galeria de widgets, no estilo do iPhone) | ✅ Concluída |
| 9. Importar a fatura em PDF do banco (XP primeiro) | Em teste |

## Ideias para depois

- **Tour no primeiro acesso:** quando o app estiver perto do final, um passo a passo bem explicativo pelas telas no primeiro acesso, com botão "Pular".
- **"Recebi o crédito de volta":** zerar o crédito de estorno quando o banco devolve o saldo na conta corrente.

## Decisões combinadas

| Assunto | Decisão | Onde entra |
|---|---|---|
| Compra no dia do fechamento | Pergunta no cadastro de cada cartão ("fatura atual ou seguinte?"); padrão: seguinte | Etapa 4 ✅ |
| Data da compra sem data informada | Data e hora do registro, no fuso configurado no celular (sem usar localização) | ✅ |
| Duplicidade | Pedir confirmação só para compras repetidas na mesma mensagem; mensagens separadas são compras distintas | ✅ |
| Bebidas e bares | Categoria "Entretenimento e lazer" (junto com ingressos, shows etc.) | Núcleo ✅ |

## Organização

| Pasta / arquivo | O que é |
|---|---|
| `nucleo/` | Regras em Python puro: valores, interpretação do texto, categorias, ciclos e parcelas |
| `config/settings/base.py` | Configurações comuns, incluindo headers de segurança e CSP |
| `config/settings/dev.py` | Desenvolvimento local (lê o arquivo `.env`) |
| `config/settings/prod.py` | Produção: HTTPS obrigatório, cookies seguros, HSTS |
| `contas/` | Modelo de usuário (login pelo e-mail) |
| `templates/allauth/`, `templates/account/` | Ajustes visuais e de tradução das telas de conta |
| `faturas/` | Cartões, faturas, compras e parcelas; `servicos.py` concentra as regras de gravação |
| `paginas/` | Página inicial e `/saude/` (verificação usada pela hospedagem) |
| `faturas/views.py`, `faturas/templates/` | Telas: painel da fatura com registro rápido e cadastro de cartões |
| `static/` | CSS, fonte IBM Plex Sans (licença OFL), ícones e manifesto para instalar no celular |
| `tests/` | Testes automáticos |
| `.env.example` | Modelo das variáveis de ambiente. O `.env` real nunca vai para o GitHub |
| `docker-compose.yml` | PostgreSQL local, para quem for rodar no próprio computador |

## Rodar no próprio computador (opcional, para quem programa)

Requisitos: Python 3.12 ou mais novo e Docker.

```bash
docker compose up -d                      # sobe o PostgreSQL local
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                      # depois preencha DJANGO_SECRET_KEY
python3 manage.py migrate
python3 manage.py createcachetable           # tabela usada pelo limite de tentativas
python3 -m pytest                         # roda os testes
python3 manage.py runserver               # abre em http://localhost:8000
```

## Publicar (Render + Neon + Brevo, plano gratuito)

Nenhuma senha ou chave fica no GitHub. Elas são coladas direto no painel do Render.

1. **Neon** (banco de dados): crie um projeto na região **AWS US East 1 (N. Virginia)**, a mesma do site. Copie o endereço de conexão (começa com `postgresql://`).
2. **Brevo** (e-mails de cadastro e senha): crie a conta, cadastre e confirme um e-mail remetente em *Senders*, e gere uma chave em *SMTP & API → API Keys*.
3. **Render** (site): *New → Blueprint*, escolha este repositório. O `render.yaml` cria o serviço. Preencha:
   - `DATABASE_URL`: o endereço do Neon;
   - `BREVO_API_KEY`: a chave do Brevo;
   - `DJANGO_EMAIL_REMETENTE`: `Site Finanças <e-mail confirmado no Brevo>`;
   - `DJANGO_CONTATO_PRIVACIDADE`: e-mail para pedidos sobre dados pessoais.
4. A cada envio para o GitHub (ramo `main`), o Render publica de novo sozinho (`build.sh`: instala, prepara os arquivos e atualiza o banco).

Para conferir qual versão está no ar, abra `/saude/`: o campo `versao` mostra o commit publicado.

Limites do plano gratuito: o site dorme depois de 15 minutos sem acesso e leva cerca de 1 minuto para acordar; o banco tem 1 GB; o Brevo envia até 300 e-mails por dia.
