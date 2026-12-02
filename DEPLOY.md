# Deploy em produção — DownLoAd

Guia para colocar o sistema no ar em uma VPS com **HTTPS automático**, Postgres e backup.
Custo estimado: **R$ 44,99/mês** (VM) + domínio opcional.

## Arquitetura

```
Internet (HTTPS)
      │
   ┌──▼──────────────┐
   │ Caddy (443/80)  │  certificado Let's Encrypt automático
   └──┬───────────┬──┘
      │ /static/* │ /*
      │           │
      │      ┌────▼─────────┐      ┌──────────────┐
      │      │ Django        │─────▶│ PostgreSQL 17│
      │      │ gunicorn :8000│      │ volume pgdata│
      │      └────┬─────────┘      └──────────────┘
      │           │
      │      volumes: media, private_media
      │
   volume staticfiles (collectstatic)
```

Tudo sobe com um comando (`docker compose up -d --build`). Banco, arquivos e certificados ficam em volumes persistentes.

---

## Antes de começar

Você precisa de:

- Conta na [Magalu Cloud](https://magalu.cloud) com cartão (cobrança em reais, dados no Brasil).
- Um nome de domínio **ou** um subdomínio gratuito (passo 2).
- Acesso SSH à máquina.

> O repositório é público: `https://github.com/raulDEVzzz/gestao-download.git`.

---

## Passo 1 — Criar a VM

No console da Magalu Cloud:

1. **Virtual Machines → Criar VM**.
2. Imagem: **Ubuntu 24.04 LTS** (ou 22.04).
3. Tipo: **BV 1 vCPU / 2 GB RAM / 20 GB** — R$ 44,99/mês (cobrança por segundo).
4. Adicione sua **chave SSH pública** (ou deixe gerar e baixe a chave).
5. Crie e anote o **IP público**.

Se houver firewall/security group no console, libere as portas **22, 80 e 443**.

---

## Passo 2 — Dar um nome ao servidor (DNS)

O Caddy precisa de um **nome** para emitir certificado; IP puro não recebe certificado confiável.

**Opção A — domínio próprio (recomendado, ~R$ 40/ano no Registro.br)**
Compre `suaong.org.br` e crie um registro **A**:

| Tipo | Nome | Valor |
|---|---|---|
| A | `sistema` | IP da VM |

Resultado: `sistema.suaong.org.br`.

**Opção B — DuckDNS (grátis)**
1. Acesse [duckdns.org](https://www.duckdns.org), entre com GitHub/Google.
2. Crie um subdomínio, ex.: `suaong`.
3. No campo `current ip`, informe o IP da VM e clique em **update ip**.

Resultado: `suaong.duckdns.org`.

**Opção C — sslip.io (grátis, sem cadastro)**
Use o próprio IP com hífens: `203-0-113-10.sslip.io`.

Teste a propagação (no seu PC):

```powershell
nslookup suaong.duckdns.org
```

Deve retornar o IP da VM.

---

## Passo 3 — Preparar a máquina

```bash
ssh ubuntu@SEU_IP
```

Dentro do servidor:

```bash
sudo apt update && sudo apt upgrade -y

# Docker + Compose
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker

docker --version
docker compose version

# Firewall
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable

sudo apt install -y git
```

---

## Passo 4 — Baixar o projeto

```bash
sudo mkdir -p /opt && sudo chown "$USER" /opt
cd /opt
git clone https://github.com/raulDEVzzz/gestao-download.git gestao-download
cd gestao-download
```

---

## Passo 5 — Configurar as variáveis

```bash
cp .env.production.example .env.production

# Gere os dois segredos e guarde o resultado
openssl rand -base64 48   # SECRET_KEY
openssl rand -hex 24      # POSTGRES_PASSWORD
```

Edite:

```bash
nano .env.production
```

Troque **somente estas linhas**:

| Variável | Valor |
|---|---|
| `SITE_ADDRESS` | `sistema.suaong.org.br` (sem `https://`) |
| `ALLOWED_HOSTS` | `sistema.suaong.org.br,127.0.0.1` |
| `CSRF_TRUSTED_ORIGINS` | `https://sistema.suaong.org.br` |
| `SECRET_KEY` | a chave gerada com `openssl rand -base64 48` |
| `POSTGRES_PASSWORD` | a senha gerada com `openssl rand -hex 24` |
| `DATABASE_URL` | `postgresql://gestao:SUA_SENHA@db:5432/gestao` |

> Use senha só com letras/números (hex é ideal) porque ela entra na `DATABASE_URL`.
> **Defina a senha antes do primeiro `up`**: o Postgres grava a senha no volume na criação e não a altera depois.

Salve com `Ctrl+O`, `Enter`, `Ctrl+X`.

---

## Passo 6 — Subir o sistema

```bash
docker compose up -d --build
```

O que acontece na primeira execução:

1. Baixa e compila a imagem Python.
2. Instala as dependências (`requirements-prod.txt`, inclui gunicorn).
3. `collectstatic` copia CSS/JS para o volume `staticfiles`.
4. `migrate` cria as tabelas no Postgres.
5. Gunicorn inicia na porta 8000 (interna).
6. Caddy solicita o certificado e ativa HTTPS.

Acompanhe:

```bash
docker compose ps
docker compose logs -f web
docker compose logs -f caddy
```

Quando `web` estiver `healthy`, abra no navegador:

```
https://sistema.suaong.org.br
```

---

## Passo 7 — Criar o administrador

```bash
docker compose exec web python manage.py createsuperuser
```

O superusuário é tratado como administrador pelo sistema. Depois entre em `/usuarios/login/`.

> O banco sobe vazio: os dados de demonstração do `db.sqlite3` **não** vão para produção (e é assim que deve ser).

---

## Passo 8 — Backup automático

```bash
chmod +x scripts/backup.sh
./scripts/backup.sh          # teste manual
crontab -e
```

Adicione a linha (backup diário às 2h):

```cron
0 2 * * * cd /opt/gestao-download && ./scripts/backup.sh >> backups/backup.log 2>&1
```

O script gera `backups/db-AAAAMMDD-HHMMSS.sql.gz` e `backups/private_media-...tar.gz`, mantendo 30 dias.

### Restaurar

```bash
# Banco
gunzip -c backups/db-20260101-020000.sql.gz | \
  docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

# Arquivos privados
docker compose exec -T web tar -xzf - -C /app < backups/private_media-20260101-020000.tar.gz
```

### Backup fora do servidor (recomendado)

Backup no mesmo disco não protege contra perda da máquina. Instale o `rclone` e envie para o **Cloudflare R2** (10 GB grátis) ou Backblaze B2:

```bash
sudo apt install -y rclone
rclone config          # crie um remote S3 apontando para o R2
```

Adicione ao final do `scripts/backup.sh`:

```bash
rclone sync backups/ r2:gestao-download-backups/ --max-age 35d
```

---

## Atualizações

```bash
cd /opt/gestao-download
git pull
docker compose up -d --build
```

O `migrate` roda sozinho no start. Se houver mudança em variáveis, edite `.env.production` e rode `docker compose up -d`.

---

## Problemas comuns

| Sintoma | Causa provável | Correção |
|---|---|---|
| **502 Bad Gateway** | `web` não subiu (erro de config/migração) | `docker compose logs web` |
| **CSRF verification failed** | `CSRF_TRUSTED_ORIGINS` ou `ALLOWED_HOSTS` errados | Confira o domínio exato, com `https://` |
| **CSS/JS sem estilo** | `collectstatic` não rodou ou volume não montou | `docker compose exec web python manage.py collectstatic --noinput` |
| **Certificado não emitido** | DNS não aponta para a VM ou portas fechadas | `nslookup`, `sudo ufw status`, logs do `caddy` |
| **`password authentication failed`** | Senha alterada depois de criar o volume | Recrie o volume (`docker compose down -v` **apaga dados**) ou altere a senha no Postgres |
| **`server does not support SSL`** | `DB_SSLMODE` ausente | Deixe `DB_SSLMODE=disable` |
| **Erro 500 ao gerar PDF/DOCX** | Timeout do gunicorn | Aumente `--timeout 120` no `docker-compose.yml` |
| **Sessão cai rápido** | `SESSION_TIMEOUT_SEGUNDOS` | Padrão 1800s (30 min); ajuste se necessário |

---

## Checklist antes de usar com dados reais

- [ ] `DEBUG=False` e HTTPS funcionando (cadeado no navegador)
- [ ] `SECRET_KEY` e `POSTGRES_PASSWORD` únicos e guardados em local seguro
- [ ] `createsuperuser` feito com senha forte
- [ ] Backup manual testado **e restauração testada**
- [ ] Backup copiado para fora do servidor (R2/B2)
- [ ] Revisão dos perfis de acesso (master, admin, profissional, recepção)
- [ ] Política de privacidade e consentimento LGPD revisados pela ONG
- [ ] `VIACEP_ATIVO` conforme a decisão da ONG
- [ ] Nenhum dado de demonstração no banco novo

---

## Custo mensal

| Item | Valor |
|---|---|
| VM Magalu Cloud BV 1 vCPU / 2 GB / 20 GB | R$ 44,99 |
| Domínio `.org.br` (opcional) | ~R$ 3,33/mês (R$ 40/ano) |
| Backup no Cloudflare R2 (até 10 GB) | R$ 0 |
| **Total** | **~R$ 45–48/mês** |

Sem domínio próprio, use DuckDNS/sslip.io e o total fica em **R$ 44,99/mês**.
