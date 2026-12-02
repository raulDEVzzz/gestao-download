# DownLoAd - Sistema de Gestão

Sistema web para a Associação DownLoAd acompanhar pacientes, prontuários, relatórios, aniversários, parceiros e finanças, com controle de acesso por perfil e registro de auditoria.

O projeto usa Django 5.2, SQLite por padrão e PostgreSQL quando configurado. Os arquivos de interface (Bootstrap, Bootstrap Icons e fonte Inter) ficam em `static/vendor/`, sem dependência de CDN. A consulta automática de CEP pelo ViaCEP é opcional e vem desligada.

## Requisitos

- Python 3.11 ou superior (testado em 3.13.17; o Render usa 3.12.8)
- pip
- Windows, macOS ou Linux
- SQLite (já incluído no Python) ou PostgreSQL
- Acesso à internet apenas para instalar as dependências. Com `VIACEP_ATIVO=False`, o uso normal não faz consultas externas.

## Instalação no Windows

No PowerShell, dentro da pasta do projeto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Se o PowerShell bloquear a ativação do ambiente virtual, execute uma vez:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Edite o arquivo `.env` criado. Para uso local:

- Defina `DEBUG=True`.
- Gere uma `SECRET_KEY` própria e cole o valor:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

- Deixe `DATABASE_URL` vazio para usar SQLite. O valor de exemplo aponta para PostgreSQL e deve ser removido ou comentado se você não tiver esse banco.
- Em desenvolvimento, `ALLOWED_HOSTS` pode ficar vazio; `localhost` e `127.0.0.1` são liberados automaticamente com `DEBUG=True`. Se o exemplo vier preenchido com um domínio, apague o valor ou inclua `127.0.0.1,localhost` para testar na máquina local.

Depois, crie o banco, o primeiro administrador e inicie o servidor:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Abra `http://127.0.0.1:8000`. O superusuário criado é tratado como administrador pelo sistema. Para encerrar o servidor, use `Ctrl+C`.

## Variáveis do `.env`

Nenhum valor real deve ser versionado. O arquivo `.env.example` serve apenas de modelo.

| Variável | Efeito |
|---|---|
| `SECRET_KEY` | Chave criptográfica do Django. Obrigatória em produção, com pelo menos 50 caracteres e sem o prefixo `django-insecure-`. Com `DEBUG=True` e valor vazio, uma chave temporária é gerada a cada início. |
| `DEBUG` | `True` mostra detalhes de erro e libera `localhost`. Em produção deve ser `False`. Padrão: `False`. |
| `ALLOWED_HOSTS` | Domínios ou IPs aceitos, separados por vírgula. Obrigatório quando `DEBUG=False`. |
| `DATABASE_URL` | Endereço do PostgreSQL. Vazio usa o arquivo `db.sqlite3`. |
| `FOTO_MAX_PIXELS` | Limite de pixels da foto original, checado antes de decodificar. Padrão: `50000000` (50 MP). |
| `SESSION_TIMEOUT_SEGUNDOS` | Tempo de inatividade até encerrar a sessão. Padrão: `1800` (30 minutos). |
| `ACESSO_RESTRITO_ATIVO` | Ativa a restrição de horário para profissionais e recepção. Padrão: `False`. Administradores não são restringidos. |
| `ACESSO_HORARIO_INICIO` | Início do horário permitido, no formato `HH:MM`. Padrão: `08:00`, somente de segunda a sexta. |
| `ACESSO_HORARIO_FIM` | Fim do horário permitido, no formato `HH:MM`. Padrão: `18:00`. |
| `ACESSO_REDES_PERMITIDAS` | Redes em formato CIDR, validadas no startup. Mantida para `ip_permitido()`; não é usada na restrição de acesso por horário. |
| `TRUSTED_PROXIES` | IPs de proxies confiáveis que podem informar o IP real pelo cabeçalho `X-Forwarded-For`. |
| `VIACEP_ATIVO` | `False` (padrão) mantém o CEP como campo manual e não faz requisição externa. `True` mostra o botão de busca e consulta `viacep.com.br` pelo navegador. |
| `SECURE_SSL_REDIRECT` | Redireciona HTTP para HTTPS. Padrão: `True` quando `DEBUG=False`. |
| `SESSION_COOKIE_SECURE` | Envia o cookie de sessão apenas por HTTPS. Padrão: `True` quando `DEBUG=False`. |
| `CSRF_COOKIE_SECURE` | Envia o cookie CSRF apenas por HTTPS. Padrão: `True` quando `DEBUG=False`. |
| `SECURE_HSTS_SECONDS` | Tempo de HSTS em segundos. Padrão: `31536000` em produção e `0` em desenvolvimento. |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | Inclui subdomínios no HSTS. Padrão: `False`. |
| `SECURE_HSTS_PRELOAD` | Permite solicitar inclusão na lista de preload do HSTS. Padrão: `False`. |
| `USE_X_FORWARDED_PROTO` | Confia no cabeçalho `X-Forwarded-Proto` para identificar HTTPS atrás de proxy. Padrão: `False`. |
| `ENTIDADE_NOME` | Nome da entidade usado em relatórios e mensagens. |
| `ENTIDADE_CNPJ` | CNPJ usado em relatórios. |
| `ENTIDADE_ENDERECO` | Endereço usado em relatórios. |
| `ENTIDADE_TELEFONE` | Telefone usado em relatórios. |
| `ENTIDADE_EMAIL` | E-mail usado em relatórios. |
| `ENTIDADE_LOGO` | Caminho da logo usada nos relatórios. Padrão: `static/img/logo_equipe_relatorio.png`. |
| `WHATSAPP_MENSAGEM_ANIVERSARIO` | Texto do link de WhatsApp. Aceita `{nome}` e `{entidade}`. |

## Como rodar os testes

Com o ambiente virtual ativado:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Os testes usam um banco separado e não alteram os dados locais. `makemigrations --check --dry-run` confirma que não há alterações de modelo sem migração.

## Deploy

Dois caminhos documentados:

- **VPS com domínio próprio (recomendado para dados reais):** [`DEPLOY.md`](DEPLOY.md) — Docker Compose + Caddy + PostgreSQL, ~R$ 45/mês, backup automatizado.
- **Validação gratuita (Render + Neon + Cloudflare R2):** [`DEPLOY-GRATIS.md`](DEPLOY-GRATIS.md) — R$ 0/mês, com os limites do plano free. Use apenas dados fictícios; o Render free não é indicado para produção.

O código é o mesmo nos dois caminhos; mudam as variáveis de ambiente e o storage dos arquivos privados (`PRIVATE_STORAGE_BACKEND=local` na VPS, `s3` no Render).

## Perfis de usuário e acessos

| Perfil | O que acessa |
|---|---|
| Master | Mesmas permissões administrativas do administrador. |
| Administrador | Todos os pacientes, dados clínicos, prontuários, relatórios, parceiros, financeiro, usuários e auditoria. Pode cadastrar e editar pacientes e usuários. |
| Profissional de Saúde | Apenas os pacientes vinculados a ele. Pode consultar o diretório de todos os pacientes e solicitar vínculo, mas o cadastro completo e os prontuários só ficam disponíveis após aprovação. Pode criar registros clínicos, consultar os registros da equipe para o mesmo paciente e gerar relatórios. Edita apenas os próprios registros. Não acessa parceiros, financeiro, usuários ou auditoria. |
| Recepcionista | Todos os pacientes, para dados administrativos e aniversários no seu escopo. Pode cadastrar novos pacientes (sem editar os existentes), aprovar ou recusar solicitações de vínculo, gerar relatórios em PDF/DOCX e gerenciar parceiros e o financeiro com acesso total. Não acessa as telas de prontuários (não cria, edita nem consulta registros), mas pode gerar relatórios em PDF/DOCX, com cada geração registrada na auditoria. Não acessa usuários nem auditoria. |

Todos os perfis autenticados acessam o painel inicial, o próprio perfil, a troca de senha e a página "Sobre a ONG". As fotos de pacientes e os anexos de prontuário são servidos por rotas privadas, com verificação de permissão.

## Estrutura de pastas

| Pasta | Conteúdo |
|---|---|
| `core/` | Configurações do Django, rotas principais, regras de horário/rede e normalização de texto. |
| `usuarios/` | Usuário personalizado, perfis, login, logout, troca e redefinição de senha, bloqueio por tentativas e comandos de manutenção. |
| `pacientes/` | Cadastro e busca de pacientes, endereço, foto privada, arquivamento, vínculo com profissionais, aniversários, painel e página da ONG. |
| `prontuarios/` | Registros clínicos, versões auditadas, anexos privados, download e relatórios em PDF/DOCX. |
| `parceiros/` | Cadastro de parceiros, contatos, documentos, histórico de contribuições e ativação/inativação. |
| `financeiro/` | Projetos, contribuições, despesas, saldos e painel financeiro. |
| `auditoria/` | Registro imutável de acessos e ações sensíveis, com filtros para administradores. |
| `templates/` | Páginas HTML organizadas por app. |
| `static/` | CSS, JavaScript, imagens e bibliotecas locais em `static/vendor/`. |
| `media/` e `private_media/` | Arquivos enviados. Fotos e anexos clínicos ficam em `private_media/`, fora do acesso público. |
| `docs/` | Histórico do projeto: diagnóstico, plano, apresentação, revisão de código e métricas de SQA. |
| `backups/` | Área local de backups; não versionada. |

## Documentação

O índice dos documentos está em [`docs/README.md`](docs/README.md): estado atual
do sistema, revisão de código, métricas de SQA e registro histórico.

## Antes de usar com dados reais

- Para dados reais de pacientes, use a VPS no Brasil ([`DEPLOY.md`](DEPLOY.md)). A variante gratuita ([`DEPLOY-GRATIS.md`](DEPLOY-GRATIS.md)) serve apenas para validação com dados fictícios.
- Publique somente com HTTPS e `DEBUG=False`.
- Defina uma `SECRET_KEY` própria, longa e secreta, e um `ALLOWED_HOSTS` explícito.
- Use PostgreSQL em produção e configure um servidor WSGI/ASGI adequado; o `runserver` é apenas para desenvolvimento.
- Implante backup automático do banco e de `private_media/`, com teste periódico de restauração.
- Crie um banco novo, sem os dados de demonstração usados no desenvolvimento.
- Revise a política de privacidade, o consentimento LGPD e quem terá acesso aos dados clínicos.
- Mantenha `VIACEP_ATIVO=False` se a ONG não quiser que o CEP digitado seja enviado a um serviço externo.

### Arquivos estáticos em produção

Com `DEBUG=False` o Django não serve `/static/`. Antes de iniciar o serviço, rode:

```bash
python manage.py collectstatic --noinput
```

Depois publique `staticfiles/` pelo proxy reverso. Exemplo em Nginx:

```nginx
location /static/ {
    alias /caminho/para/o/projeto/staticfiles/;
}
```

O projeto já inclui **WhiteNoise** (`whitenoise.middleware.WhiteNoiseMiddleware` logo após `SecurityMiddleware`), então o próprio processo entrega `staticfiles/` quando não há um proxy reverso — é o caso do Render. Na VPS, o Caddy serve `/static/*` diretamente do volume e o WhiteNoise fica apenas como fallback.
