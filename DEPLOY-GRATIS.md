# Deploy gratuito para validação — DownLoAd

Guia para colocar o sistema no ar **sem custo mensal**, usando **Render + Neon + Cloudflare R2**, e validar com a equipe antes de contratar uma VPS.

> **Use apenas dados fictícios nesta etapa.** O Render declara que serviços free não são para produção, e os dados ficam em servidores nos Estados Unidos. Para dados reais de pacientes, veja [`DEPLOY.md`](DEPLOY.md) (VPS no Brasil) e revise a LGPD com a ONG.

## Arquitetura

```
Internet (HTTPS)
      │
      ▼
┌─────────────────────────────┐
│ Render Free (Virgínia/EUA)  │
│ Django + gunicorn           │
│ WhiteNoise (CSS/JS/imagens) │
└──────┬───────────────┬──────┘
       │               │
       │               └──▶ Cloudflare R2 (bucket privado)
       │                      fotos e anexos
       ▼
┌─────────────────────────────┐
│ Neon Postgres Free          │
│ us-east-1, banco vazio      │
└─────────────────────────────┘
```

- **Render** executa o Django e entrega as páginas. Dorme após 15 minutos sem acesso.
- **Neon** guarda o banco. Escala a zero após 5 minutos sem consultas.
- **R2** guarda fotos e anexos. O bucket é privado; os arquivos só saem pelas views autenticadas.
- Não há disco persistente: tudo que precisa durar está no Neon ou no R2.
- O `db.sqlite3` de demonstração **não** é usado. O banco começa vazio.

## Limites do plano gratuito

| Serviço | Limite | Efeito prático |
|---|---|---|
| Render web | 0,1 CPU, 512 MB RAM, 750 h/mês, 5 GB de saída/mês | Dorme após 15 min; a primeira visita leva ~1 min. Sem cartão, se estourar os 5 GB o serviço é suspenso até o mês seguinte. |
| Neon | 1 GB de banco, 100 CU-h/mês, 5 GB de rede/mês, restore de 6 h | Suficiente para validação. Se estourar, o compute é suspenso até o próximo mês; os dados continuam. |
| R2 | 10 GB, 1 milhão de operações Classe A, 10 milhões Classe B, egress grátis | Aproximadamente 1.000 anexos de 10 MB. |
| Custo | **R$ 0/mês** | Neon e Render não pedem cartão. O R2 pode pedir cartão para ativar; dentro do free tier não há cobrança. |

> O Postgres free do Render expira em 30 dias; por isso usamos o Neon.
> O Render documenta que serviços free **não são para produção**.

## Antes de começar

Você precisa de:

- Conta no [GitHub](https://github.com) com o repositório `raulDEVzzz/gestao-download`.
- Conta no [Render](https://render.com) (pode entrar com GitHub).
- Conta no [Neon](https://neon.com) (pode entrar com GitHub/Google).
- Conta no [Cloudflare](https://dash.cloudflare.com).
- O código com `render.yaml` na **raiz** do repositório.

### Passo 0 — Enviar o código para o GitHub

O Render implanta a partir do GitHub. Se as alterações ainda não foram enviadas:

```powershell
git add .
git commit -m "chore: adiciona deploy gratuito (Render + Neon + R2)"
git push origin main
```

Confirme que `render.yaml`, `requirements-free.txt` e `DEPLOY-GRATIS.md` aparecem no repositório.

## Passo 1 — Criar o banco no Neon

1. Acesse [neon.com](https://neon.com) e crie a conta. O plano Free não pede cartão.
2. Clique em **New Project**.
3. Preencha:
   - **Name:** `gestao-download`
   - **Postgres version:** a padrão (17)
   - **Region:** **AWS us-east-1 (N. Virginia)** — a mesma região do Render.
   - **Database name:** `neondb` (padrão)
4. Clique em **Create project**.
5. No painel do projeto, clique em **Connect**.
6. Selecione a branch `main`, o banco `neondb` e o role `neondb_owner`.
7. **Desmarque** "Connection pooling" (use a conexão direta).
8. Copie a **connection string**. Ela se parece com:

```
postgresql://neondb_owner:SENHA@ep-xxxxx.us-east-1.aws.neon.tech/neondb?sslmode=require
```

9. Guarde essa string. Ela será o `DATABASE_URL` no Render.

> **Por que conexão direta?** O `migrate` e o Django funcionam sem as restrições do PgBouncer. Se um dia houver muitas conexões simultâneas, o Neon oferece a variante com `-pooler` no host.
>
> O Neon gera a senha e a coloca codificada na URL. O `settings.py` decodifica usuário e senha com `unquote`, então caracteres especiais funcionam.
>
> O Neon free **não apaga** o banco por inatividade: o compute escala a zero após 5 min e volta na primeira consulta (geralmente em menos de 1 s). O Render também dorme; a primeira visita depois de um tempo parado pode levar ~1 min.

## Passo 2 — Criar o bucket no Cloudflare R2

1. Acesse [dash.cloudflare.com](https://dash.cloudflare.com) → **R2** → **Enable R2** (ou **Get started**).
   - Se pedir cartão, cadastre; o uso dentro do free tier não é cobrado.
2. Clique em **Create bucket**.
3. Preencha:
   - **Bucket name:** `gestao-download-private` (se estiver em uso na sua conta, acrescente um sufixo, ex.: `gestao-download-private-ong`).
   - **Location:** **North America** (ou **Automatic**). Não dá para mudar depois.
4. **Não** habilite acesso público, domínio customizado nem `r2.dev`. O bucket deve continuar privado.
5. Crie o token de acesso:
   - **R2** → **Manage R2 API Tokens** → **Create API token**.
   - **Token name:** `gestao-download-render`.
   - **Permissions:** **Object Read & Write**.
   - **Specify bucket:** selecione o bucket criado.
   - **TTL:** forever (ou 1 ano).
   - Clique em **Create API Token**.
6. Copie e guarde (o secret aparece uma vez):
   - **Access Key ID**
   - **Secret Access Key**
   - **Endpoint S3:** `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`
     (o Account ID aparece na URL do dashboard e na página do bucket)

> O endpoint **não** inclui o nome do bucket. O `django-storages` monta o caminho.
> O prefixo `private/` é aplicado pelo sistema; os objetos ficam em `private/pacientes/...` e `private/prontuarios/...`.

## Passo 3 — Criar o serviço no Render

1. Acesse [dashboard.render.com](https://dashboard.render.com) → **New** → **Blueprint**.
2. Conecte o GitHub e selecione o repositório `raulDEVzzz/gestao-download`, branch `main`.
3. O Render lê o `render.yaml` e mostra o serviço `gestao-download`.
4. Preencha as variáveis marcadas com `sync: false` (as demais já vêm do arquivo):

| Variável | Valor |
|---|---|
| `SECRET_KEY` | Gere uma chave com 50+ caracteres (comando abaixo) |
| `ADMIN_EMAIL` | E-mail do administrador |
| `ADMIN_PASSWORD` | Senha forte do admin (guarde no gerenciador de senhas) |
| `DATABASE_URL` | Connection string do Neon |
| `S3_BUCKET_NAME` | Nome do bucket R2 |
| `S3_ENDPOINT` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` |
| `S3_ACCESS_KEY_ID` | Access Key ID do token R2 |
| `S3_SECRET_ACCESS_KEY` | Secret Access Key do token R2 |

Gere a `SECRET_KEY` no seu computador:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

5. Clique em **Apply** / **Create Blueprint**.
6. Acompanhe o deploy em **Logs**. O build executa:
   - `pip install -r requirements-free.txt`
   - `python manage.py collectstatic --noinput`
7. O start executa, nesta ordem:
   - `python manage.py migrate --noinput`
   - `python manage.py criar_admin`
   - `gunicorn core.wsgi:application --bind 0.0.0.0:$PORT ...`
8. Quando o status ficar **Live**, abra a URL exibida no topo, no formato:

```
https://gestao-download.onrender.com
```

> Se o nome `gestao-download` já estiver em uso, o Render adiciona um sufixo. O `settings.py` lê `RENDER_EXTERNAL_HOSTNAME` e ajusta `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` sozinho; não é preciso editar nada.
>
> O health check usa `/healthz/`, que não consulta o banco (o Neon pode estar dormindo sem derrubar o deploy).

### O que o `render.yaml` já configura

- Python 3.12.8, região Virgínia, plano free.
- `DEBUG=False`, HTTPS obrigatório, cookies seguros e HSTS.
- `PRIVATE_STORAGE_BACKEND=s3`, `S3_REGION=auto`, `S3_PRIVATE_PREFIX=private`.
- `ALLOWED_HOSTS=127.0.0.1` + host do Render; `CSRF_TRUSTED_ORIGINS` + origem do Render.
- `SECURE_REDIRECT_EXEMPT=^healthz/$`.
- `ALLOW_SQLITE=False` (produção exige Postgres).
- `ACESSO_RESTRITO_ATIVO=False` (a restrição por horário pode ser ligada depois).
- `VIACEP_ATIVO=True` (consulta feita pelo navegador; desligue se não quiser).

## Passo 4 — Primeiro acesso e teste

1. Abra a URL do Render. Ela deve redirecionar para `/usuarios/login/`.
2. Entre com:
   - **Usuário:** `admin`
   - **Senha:** a `ADMIN_PASSWORD` que você definiu.
3. Troque a senha pelo próprio sistema (menu do usuário) ou mantenha a senha forte no gerenciador.
4. Faça o teste de ponta a ponta com **dados fictícios**:
   - [ ] Criar um paciente de teste.
   - [ ] Enviar uma foto e visualizá-la.
   - [ ] Criar um prontuário e anexar um PDF ou imagem.
   - [ ] Baixar o anexo.
   - [ ] Gerar um relatório em PDF.
   - [ ] Sair e entrar de novo.
   - [ ] Conferir se o CSS/JS carregou (a página não pode estar "crua").
5. No Cloudflare R2, abra o bucket e confirme os objetos em `private/`:
   - `private/pacientes/...` (fotos)
   - `private/prontuarios/...` (anexos)
6. Confirme que o bucket **não** tem URL pública. O acesso direto por `https://...r2.dev/...` deve falhar; o download só funciona logado, pelas views do sistema.

> Se o login falhar, confira os logs do Render: o `criar_admin` deve ter escrito `Administrador 'admin' criado.` no primeiro deploy.
> Se você mudou `ADMIN_PASSWORD` depois, o comando **não** altera a senha existente. Use `ADMIN_RESET=1` (veja abaixo) ou a tela de troca de senha.

## Passo 5 — Atualizações e manutenção

### Atualizar o sistema

```powershell
git add .
git commit -m "feat: ..."
git push origin main
```

O Render detecta o push e refaz o deploy. O `migrate` roda automaticamente no start.

### Redefinir a senha do admin

No painel do Render → serviço → **Environment**:

1. Defina `ADMIN_RESET=1`.
2. Faça um **Manual Deploy** (ou espere o próximo).
3. Depois do deploy, **remova** `ADMIN_RESET` (ou defina `0`).

O comando `criar_admin` usa `ADMIN_PASSWORD` para redefinir a senha quando `ADMIN_RESET=1`.

### Remover a senha do ambiente

Depois do primeiro deploy, você pode apagar `ADMIN_PASSWORD` do painel. O `criar_admin` passa a imprimir `ADMIN_PASSWORD não definido; nada a fazer.` e o sistema continua funcionando. Guarde a senha no gerenciador; se perder, use `ADMIN_RESET=1` com uma nova senha.

## Passo 6 — Backup mínimo

O plano free não tem backup automático completo. Para a validação:

- **Neon:** o free tem **instant restore de 6 horas** (até 1 GB de histórico) e **1 snapshot manual**. Antes de uma mudança importante, crie um snapshot em **Neon Console → Snapshots → Create snapshot**.
- **Banco fora do Neon (opcional):** se tiver `pg_dump` instalado, gere um dump com a connection string do Neon:

```powershell
pg_dump "postgresql://neondb_owner:SENHA@ep-xxxxx.us-east-1.aws.neon.tech/neondb?sslmode=require" -Fc -f backup-neon.dump
```

- **R2:** os objetos não têm backup automático. Para a validação, mantenha os arquivos originais no computador da ONG. Se precisar copiar o bucket, use o `rclone` ou o `aws s3 sync` apontando para o endpoint do R2.

> Para dados reais, o backup precisa ser automático, testado e guardado fora do servidor. O [`DEPLOY.md`](DEPLOY.md) traz o script `scripts/backup.sh` e o cron diário.

## Limites, LGPD e quando sair do gratuito

- O Render free **dorme** após 15 min e tem **5 GB/mês** de saída. Para um grupo pequeno em validação, é suficiente; para uso diário intenso, não.
- O Neon free tem **1 GB** de banco. Se encher, as operações de escrita falham até liberar espaço.
- O R2 free tem **10 GB**. Anexos de prontuário têm limite de 10 MB cada.
- Os dados ficam nos **EUA** (Render Virgínia, Neon us-east-1, R2). Isso envolve transferência internacional de dados. Para dados reais de pacientes, avalie a LGPD com a ONG e prefira a VPS no Brasil.
- O Render declara que serviços free **não são para produção** (sem SLA, sem disco persistente, sem backup).
- **Critérios para migrar para a VPS:**
  - A equipe aprovou o sistema e vai usar com dados reais.
  - Precisa de disponibilidade sem cold start.
  - Precisa de backup automático e restauração testada.
  - Precisa de conformidade/LGPD com dados no Brasil.

A migração é só trocar as variáveis: o mesmo código roda na VPS com `PRIVATE_STORAGE_BACKEND=local` (ou mantendo o R2), `DATABASE_URL` do Postgres da VPS e `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` do domínio próprio. O passo a passo está em [`DEPLOY.md`](DEPLOY.md).

## Problemas comuns

| Sintoma | Causa provável | Correção |
|---|---|---|
| Build falha em `pip install` | Dependência sem wheel para Linux/Python 3.12 | As wheels de `requirements-free.txt` foram validadas; veja o log exato |
| `ImproperlyConfigured: Defina uma SECRET_KEY` | `SECRET_KEY` ausente ou com menos de 50 caracteres | Gere outra e cole no painel |
| `ImproperlyConfigured: Defina ALLOWED_HOSTS` | Blueprint não aplicou as variáveis | Confira `ALLOWED_HOSTS=127.0.0.1` no painel |
| `DisallowedHost` no health check | Host do Render fora de `ALLOWED_HOSTS` | Confirme `RENDER_EXTERNAL_HOSTNAME` no ambiente; o settings adiciona sozinho |
| 502 Bad Gateway | Processo caiu (config, banco ou storage) | Veja **Logs**; confira `DATABASE_URL` e as variáveis `S3_*` |
| `CSRF verification failed` | Domínio customizado não confiável | Adicione o domínio em `ALLOWED_HOSTS` e `https://dominio` em `CSRF_TRUSTED_ORIGINS` |
| CSS/JS sem estilo | `collectstatic` falhou ou WhiteNoise não está ativo | Confira o build e o middleware; rode `collectstatic` de novo |
| `PRIVATE_STORAGE_BACKEND=s3 exige: ...` | Falta variável do R2 | Preencha `S3_BUCKET_NAME`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` |
| `SignatureDoesNotMatch` / 403 no upload | Chave, secret ou endpoint errados | Gere outro token no R2 e atualize as três variáveis |
| `password authentication failed` no Neon | Senha/role alterados ou URL incompleta | Copie a connection string de novo no Neon |
| Primeira visita demora ~1 min | Cold start do Render free | Normal; o serviço acorda e passa a responder |
| `criar_admin` diz que o usuário já existe | Comportamento idempotente | Normal; use `ADMIN_RESET=1` para trocar a senha |
| Login bloqueado após várias tentativas | Limite progressivo por usuário/IP | Espere o tempo indicado ou limpe `TentativaAcesso` no admin |
| `Too many connections` no Neon | Muitas conexões simultâneas | Use a connection string com `-pooler` ou reduza a concorrência |

> **Sobre o IP no Render:** o Django vê o IP do proxy do Render, não o do visitante. O limite de tentativas por IP vira um limite compartilhado pela equipe. Para a validação, isso é aceitável; na VPS com Caddy, `TRUSTED_PROXIES` já resolve.

## Checklist final

- [ ] Código com `render.yaml` na raiz do GitHub
- [ ] Projeto Neon criado em us-east-1, connection string guardada
- [ ] Bucket R2 privado criado
- [ ] Token R2 com Object Read & Write e endpoint anotados
- [ ] Blueprint do Render aplicado com todas as variáveis `sync: false`
- [ ] Deploy **Live** e `/healthz/` retornando `ok`
- [ ] Login com `admin` funcionando
- [ ] Foto de paciente enviada e visualizada
- [ ] Anexo de prontuário enviado e baixado
- [ ] Objetos aparecendo em `private/` no R2
- [ ] Relatório PDF gerado
- [ ] Dados de teste são fictícios
- [ ] Equipe recebeu a URL e as credenciais
- [ ] Decisão registrada: continuar no free para validação ou migrar para a VPS

## Custo

| Item | Free | Se ultrapassar |
|---|---|---|
| Render web (750 h, 5 GB) | R$ 0 | Sem cartão, o serviço é suspenso até o próximo mês |
| Neon Postgres (1 GB, 100 CU-h) | R$ 0 | O compute é suspenso até o próximo mês; os dados continuam |
| Cloudflare R2 (10 GB) | R$ 0 | Com cartão, cobra ~US$ 0,015/GB-mês e operações |
| **Total** | **R$ 0/mês** | — |
