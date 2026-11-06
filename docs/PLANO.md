# Plano de Implementação — Sistema de Gestão DownLoAd

> **Fase 0 — análise concluída em 24/10/2026.**
> Nenhum arquivo do sistema foi alterado. Este `PLANO.md` é o único artefato criado.
> A análise ficou restrita a schema, models, rotas, autenticação, relatórios, prontuário e pacientes; `node_modules`, builds e lockfiles foram ignorados.

---

## 1. Resumo executivo

O sistema é um monólito Django com três apps de domínio (`usuarios`, `pacientes`, `prontuarios`), templates Bootstrap e banco SQLite em desenvolvimento / PostgreSQL em produção. A suíte atual tem **45 testes e 7 falhas**, há **migrações pendentes** e a migração de auditoria do prontuário **não está aplicada no banco de desenvolvimento**.

Os 11 requisitos foram organizados em **6 fases**, cada uma com no máximo 3 itens e ordenadas por dependência:

| Fase | Itens | Requisitos |
|---|---|---|
| 1 | 3 | R1 (obrigatoriedade), R2 (busca), R4 (vínculo) |
| 2 | 3 | R3 (senha), R9 (força bruta), R8 (horário/rede) |
| 3 | 2 | R5 (anexos), R6 (auditoria) |
| 4 | 1 | R7 (relatórios) |
| 5 | 2 | R10 (aniversário), R11a (parceiros) |
| 6 | 1 | R11b (financeiro) |

Os itens R2 e R4 já estão implementados no código atual; entram como itens de consolidação, teste de regressão e documentação. R1 e R6 estão parcialmente implementados e precisam de migração/correção. Os demais estão ausentes.

Há **duas inviabilidades técnicas** que precisam de decisão antes da implementação: restrição por “rede local” quando o sistema estiver hospedado fora da ONG e envio automático pelo WhatsApp Web. As alternativas estão na seção 4.

---

## 2. Stack, execução e testes

### 2.1 Stack identificada

| Camada | Tecnologia |
|---|---|
| Linguagem | Python **3.11.9** (ambiente funcional em `.venv-novo`) |
| Framework | Django **5.2.18** |
| Banco | SQLite (`db.sqlite3`) em desenvolvimento; PostgreSQL se `DATABASE_URL` estiver definido |
| Autenticação | `AbstractUser` customizado (`usuarios.Usuario`), sessão, perfis `master`, `admin`, `profissional`, `recepcionista` |
| Frontend | Templates Django + Bootstrap 5.3.3/Bootstrap Icons via CDN + CSS/JS próprios |
| PDF | ReportLab |
| Word | python-docx |
| Outros formatos | odfpy (ODT; deve ser removido do escopo de relatórios) |
| Imagens | Pillow |
| Configuração | python-dotenv (`.env`) |
| Testes | Django `TestCase` (45 testes) |
| Build frontend | Não existe; não há Node/npm, bundler, Docker ou CI |
| Lint | Não há linter/configuração de lint no projeto |

### 2.2 Como rodar

O `.venv` existente está quebrado: o `pyvenv.cfg` aponta para `C:\Users\Paulo\...\Python310`, que não existe nesta máquina. Use o `.venv-novo` enquanto ele existir, ou recrie o `.venv` depois:

```powershell
# Ambiente que funciona hoje
.\.venv-novo\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-novo\Scripts\python.exe manage.py migrate
.\.venv-novo\Scripts\python.exe manage.py runserver
```

Alternativa recomendada para padronizar o ambiente:

```powershell
Remove-Item -Recurse -Force .venv
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Abra `http://127.0.0.1:8000`. O `.env` atual tem `DEBUG=True`, `ALLOWED_HOSTS=localhost,127.0.0.1` e uma `SECRET_KEY` de desenvolvimento. Para criar um administrador:

```powershell
.\.venv-novo\Scripts\python.exe manage.py createsuperuser
```

> **Antes de rodar manualmente:** aplique `manage.py migrate`. Hoje a migração `prontuarios.0005_versaoprontuario` está pendente e a tabela `prontuarios_versaoprontuario` não existe no banco de desenvolvimento; criar ou editar prontuário nesse banco falha ao gravar a versão de auditoria.

### 2.3 Como testar

```powershell
# Verificação de configuração
.\.venv-novo\Scripts\python.exe manage.py check

# Garante que não há modelos sem migração
.\.venv-novo\Scripts\python.exe manage.py makemigrations --check --dry-run

# Suíte completa
.\.venv-novo\Scripts\python.exe manage.py test --verbosity 2

# Por app
.\.venv-novo\Scripts\python.exe manage.py test pacientes prontuarios usuarios
```

Estado atual: `check` passa; `makemigrations --check` **falha**; `test` **falha com 7 erros**.

### 2.4 Build

Não há etapa de build de frontend. Para produção, o “build” é:

```powershell
.\.venv-novo\Scripts\python.exe manage.py collectstatic --noinput
.\.venv-novo\Scripts\python.exe manage.py check --deploy
```

O `check --deploy` atual emite 6 avisos de segurança esperados em desenvolvimento (`DEBUG=True`, `SECRET_KEY` insegura, HSTS/SSL/cookies), que precisam ser resolvidos na configuração de produção.

---

## 3. Diagnóstico atual

### 3.1 Erros e inconsistências encontrados

| # | Gravidade | Problema | Evidência / impacto |
|---|---|---|---|
| 1 | Alta | **Migrações pendentes** de campos obrigatórios | `makemigrations --check --dry-run` sai com código 1 e lista `pacientes.telefone`, `pacientes.parentesco_responsavel` e `usuarios.telefone` |
| 2 | Alta | **Migração de auditoria não aplicada** no banco de desenvolvimento | `showmigrations` mostra `prontuarios [ ] 0005_versaoprontuario`; a tabela `prontuarios_versaoprontuario` não existe. Criar/editar prontuário falha ao gravar `VersaoProntuario` |
| 3 | Alta | **7 testes falhando** | 5 em `pacientes.tests.EnderecoTests` e 2 em `prontuarios.tests.PermissoesTests`. Causa: os models já exigem `telefone`/`parentesco_responsavel`, mas os dados de teste e alguns fluxos não os enviam |
| 4 | Média | **`.venv` quebrado** | Todos os comandos com `.\.venv\Scripts\python.exe` falham com “No Python at C:\Users\Paulo\...\Python310” |
| 5 | Média | **Dados legados incompletos** | 1 usuário (`raul.admin`) e 1 paciente (id 13) com `telefone=''`; 0 pacientes com `parentesco_responsavel=''` |
| 6 | Média | **Mídia pública em desenvolvimento** | `core/urls.py` serve `MEDIA_URL` abertamente quando `DEBUG`; anexos clínicos não podem ir para `media/` sem controle de acesso |
| 7 | Média | **Documentação desatualizada** | `APRESENTACAO.md` ainda fala em 4 formatos de relatório e em autorização de profissionais pelo cadastro; o código já usa fluxo de solicitação/aprovação e exclui `profissionais` do formulário |
| 8 | Baixa | **Dependências sem versão fechada** | `requirements.txt` usa `>=`; não há lockfile, o que prejudica reprodutibilidade |
| 9 | Baixa | **Sem lint/CI** | Não há configuração de lint, análise estática ou pipeline; a única verificação automatizada é `manage.py check` + testes |

#### Falhas de teste (nomes exatos)

1. `pacientes.tests.EnderecoTests.test_cadastro_e_edicao_preservam_endereco_anterior`
2. `pacientes.tests.EnderecoTests.test_cep_salvo_separado_e_normalizado`
3. `pacientes.tests.EnderecoTests.test_cpf_opcional_e_salvo_normalizado`
4. `pacientes.tests.EnderecoTests.test_cpf_valido_com_e_sem_formatacao`
5. `pacientes.tests.EnderecoTests.test_nascimento_mesmo_formato_no_cadastro_e_edicao`
6. `prontuarios.tests.PermissoesTests.test_admin_nao_altera_vinculos_diretamente_pelo_cadastro`
7. `prontuarios.tests.PermissoesTests.test_fluxo_login_cadastro_busca_registro_e_consulta_equipe`

As falhas 1–5 vêm de `PacienteForm` sem `telefone` e `parentesco_responsavel` nos dados de teste. As falhas 6–7 vêm de POSTs de paciente sem esses campos, que retornam `200` (formulário inválido) em vez de `302` (salvo).

### 3.2 Estado atual de cada requisito

| Requisito | Estado no código | O que falta |
|---|---|---|
| R1 — telefone/parentesco obrigatórios | **Parcial**: models já estão sem `blank=True`, mas não há migração e os testes não foram atualizados | Migração, validação/normalização, limpeza de dados legados, testes |
| R2 — busca sem acento/caixa | **Implementado** em `pacientes/busca.py` e usado nas listas | Testes explícitos de acento/caixa, extração do helper para uso comum, documentação |
| R3 — troca de senha forçada + perfil | **Ausente** | Campo de controle, middleware, telas, fluxo de admin, testes |
| R4 — só admin vincula paciente/profissional | **Implementado**: profissional solicita, admin aprova; formulário e admin excluem o M2M | Testes de regressão; remover bloco morto de template; documentar |
| R5 — anexos no prontuário | **Ausente** | Model, storage privado, upload/download, validação, UI, testes |
| R6 — auditoria de prontuário | **Parcial**: `VersaoProntuario`, `auditoria.py` e gravação em criação/edição existem; migração não aplicada; UI não mostra versões; anexos não são auditados | Aplicar migração, cobrir anexos, exibir histórico, teste de imutabilidade, backfill opcional |
| R7 — relatórios PDF/Word | **Parcial**: PDF, DOCX, CSV e ODT; sem cabeçalho/logo; um profissional; pacientes não atendidos aparecem; “todos” já não existe | Cabeçalho, somente PDF/DOCX, somente pacientes atendidos, multi-profissional, escopo por vínculo, testes |
| R8 — horário comercial + rede local | **Ausente** | Middleware, configuração, verificação de IP/horário, testes; decisão sobre hospedagem |
| R9 — força bruta | **Ausente** | Model/armazenamento de tentativas, bloqueio progressivo, integração no login, testes |
| R10 — aniversário via WhatsApp Web | **Parcial**: dashboard lista aniversariantes, sem link/ação | Link `wa.me`, normalização de telefone, registro de envio, testes; decisão sobre automação |
| R11 — financeiro + parceiros | **Ausente** | Dois novos apps, models, CRUD, permissões, custo por projeto, testes |

### 3.3 Dados existentes no banco de desenvolvimento

- 8 usuários, 13 pacientes.
- 1 usuário sem telefone (`raul.admin`, perfil admin).
- 1 paciente sem telefone (id 13, ativo).
- 0 pacientes sem `parentesco_responsavel`.
- `prontuarios.0005_versaoprontuario` não aplicada; a tabela de versões não existe.

Esses dados não devem ser “corrigidos” com valores fictícios. A limpeza deve ser feita com dados reais fornecidos pela ONG (ver seção 4.3).

---

## 4. Decisões, inviabilidades e alternativas

### 4.1 Inviável exatamente como pedido

#### R8 — “profissionais só acessam na rede local da ONG” com hospedagem externa

**Por que não é viável:** se o sistema estiver hospedado fora da rede da ONG (cloud/VPS), o servidor vê o IP público de saída da ONG ou o IP do proxy, não o IP privado da máquina do profissional. Não há como o servidor distinguir “estou na rede local da ONG” de “estou em qualquer lugar atrás do mesmo NAT” com confiabilidade. Cabeçalhos como `X-Forwarded-For` podem ser falsificados se o proxy não for confiável.

**Alternativas, em ordem de recomendação:**

1. **Hospedar on-premise (recomendado se a exigência for rígida):** o servidor roda na rede da ONG; a checagem usa `REMOTE_ADDR` contra faixas privadas (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.1/32`, `::1/128`). É a única forma de realmente garantir “rede local”.
2. **VPN para os profissionais:** Tailscale/WireGuard ou VPN corporativa; restringir a faixas da VPN. Funciona com hospedagem externa e é auditável.
3. **Allowlist de IP público fixo da ONG:** funciona se a ONG tiver IP público fixo; é frágil com IP dinâmico/CGNAT e não prova “mesma rede local”. Útil apenas como camada adicional.
4. **Remover a restrição de rede e manter apenas horário comercial:** menor falsa sensação de segurança; a exigência de rede local fica explicitamente não atendida.

**Proposta para o plano:** implementar a checagem configurável por CIDRs + horário, com bypass de administradores, e documentar que a garantia de “rede local” só existe no cenário 1 ou 2. Não assumir que a hospedagem externa permitirá a checagem.

#### R10 — envio automático pelo WhatsApp Web

**Por que não é viável:** WhatsApp Web não oferece API oficial de envio; automação de navegador (Selenium/Playwright) depende de sessão logada, quebra com frequência, exige uma máquina sempre ligada e viola os termos de uso. Não é uma solução confiável para o servidor.

**Alternativas:**

1. **Click-to-chat `wa.me` (recomendado para esta fase):** o sistema monta um link `https://wa.me/<numero>?text=<mensagem>`; o colaborador clica, o WhatsApp Web/Desktop abre com a mensagem pronta e ele envia manualmente. O sistema registra “lembrete enviado” por paciente/ano. Atende ao lembrete, é estável e não automatiza a conta.
2. **WhatsApp Cloud API oficial:** envio automático real, mas exige conta Meta Business, número dedicado, templates aprovados, custo e tratamento de opt-in/LGPD. Fica como decisão futura.
3. **Automação de WhatsApp Web:** não recomendada; se for exigida, deve ser tratada como projeto separado, com risco operacional e jurídico.

**Proposta para o plano:** implementar `wa.me` com registro de envio e deixar o envio automático como pendência de decisão.

### 4.2 Decisões assumidas (confirmar antes de implementar)

| Tema | Decisão proposta |
|---|---|
| Quem é “administrador” | `perfil in ('master', 'admin')` ou `is_superuser`, como já faz `Usuario.is_admin()` |
| Relatórios | Somente **PDF** e **DOCX**; remover CSV e ODT para cumprir “PDF e Word” e reduzir superfície |
| “Paciente atendido” | Paciente com pelo menos 1 `Prontuario`; cadastro sem atendimento não aparece no relatório |
| Escopo do profissional nos relatórios | Profissional só seleciona pacientes vinculados a ele; admin seleciona qualquer paciente atendido |
| Múltiplos profissionais | Admin pode marcar 1..N profissionais; profissional vê os profissionais que atendem seus pacientes |
| Horário comercial | Segunda a sexta, 08:00–18:00, `America/Sao_Paulo`; configurável por env; feriados não considerados nesta fase |
| Rede local | CIDRs privados por padrão; configurável; administradores isentos; ver seção 4.1 |
| Anexos | Máximo 10 MB; PDF, PNG, JPG/JPEG, WEBP, DOCX, ODT; storage privado; download autenticado |
| Auditoria | Toda criação/edição de prontuário e upload/remoção de anexo gera `VersaoProntuario` imutável |
| Aniversário | Telefone do responsável primeiro; se vazio, telefone do paciente; envio manual via `wa.me` |
| Financeiro/parceiros | Acesso somente admin/master; sem conciliação bancária, plano de contas ou folha |
| Dados da entidade | Nome, CNPJ, endereço, telefone, e-mail e logo vêm de configuração/env; valores legais precisam ser fornecidos |
| Senha inicial | Usuário criado pelo admin nasce com `deve_trocar_senha=True`; usuários existentes não são forçados, salvo ação explícita |
| Backfill de telefone | Não inventar dados; listar pendências e corrigir com a ONG antes de exigir o campo em produção |

### 4.3 Fora desta implementação — pendente de decisão

| Tema | Pendência |
|---|---|
| **Google Forms** | Definir se haverá integração, em qual direção (Forms → sistema ou sistema → Forms), autenticação, mapeamento de campos e tratamento de LGPD. Nenhuma tarefa neste plano. |
| **Backup** | Definir frequência, retenção, destino (local/offsite), criptografia, responsável e teste de restauração. O diretório `backups/` atual é manual. Nenhuma tarefa neste plano. |
| **Hospedagem** | Definir on-premise vs cloud/VPS, domínio, HTTPS, banco PostgreSQL, volume persistente para mídia privada e política de atualização. Essa decisão afeta diretamente R5 e R8. Nenhuma tarefa neste plano. |

---

## 5. Fases de implementação

> Regra de ouro: cada fase termina com migrações aplicadas em uma cópia do banco, `manage.py check`, `makemigrations --check`, suíte completa verde e smoke test manual. Nenhuma fase avança com teste vermelho.

### Fase 1 — Cadastro, busca e vínculo (3 itens)

**Objetivo:** regularizar a base de pacientes/usuários, garantir busca tolerante a acentos e consolidar a regra de que só o administrador cria vínculo. É a base para relatórios, aniversários e auditoria.

#### Item 1.1 — R1: telefone e parentesco obrigatórios

**Arquivos afetados**
- `pacientes/models.py` — confirmar `telefone` e `parentesco_responsavel` sem `blank=True` (já estão assim; validar `help_text`).
- `usuarios/models.py` — confirmar `telefone` sem `blank=True` (já está assim).
- `pacientes/forms.py` — validação explícita de telefone/parentesco, normalização de espaços e, se desejado, formato de telefone (10–11 dígitos).
- `usuarios/forms.py` — validação/normalização do telefone do usuário.
- `templates/pacientes/form_paciente.html` e `templates/usuarios/form_usuario.html` — manter asteriscos e mensagens de obrigatoriedade; remover qualquer indicação de opcional.
- `pacientes/management/commands/listar_cadastros_incompletos.py` (novo) — listar usuários/pacientes sem telefone ou parentesco.
- `pacientes/tests.py`, `prontuarios/tests.py`, `prontuarios/test_integracao.py`, `pacientes/test_acompanhamento.py` — incluir `telefone` e `parentesco_responsavel` nos dados de teste.
- Migrações: `pacientes/migrations/0008_alter_paciente_telefone_alter_paciente_parentesco_responsavel.py` e `usuarios/migrations/0003_alter_usuario_telefone.py` (nomes gerados pelo Django podem variar).

**Schema / migração**
- `AlterField` em `pacientes.telefone` (`blank=False`), `pacientes.parentesco_responsavel` (`blank=False`) e `usuarios.telefone` (`blank=False`).
- **Não há mudança de nulidade no banco**: `CharField` já é `NOT NULL`; o banco aceita string vazia. A obrigatoriedade é de formulário/validação.
- Não criar data migration que invente telefone/parentesco. Criar o comando de diagnóstico e corrigir os registros reais antes de exigir o campo em produção.
- Dados conhecidos a corrigir: usuário `raul.admin` e paciente id 13.

**Passos**
1. Rodar `makemigrations` para gerar as duas migrações e revisar se são apenas `AlterField`.
2. Adicionar `clean_telefone`/`clean_parentesco_responsavel` (ou validação equivalente) para rejeitar vazio e espaços.
3. Atualizar todos os helpers de teste que criam paciente/usuário para fornecer os campos.
4. Criar o comando `listar_cadastros_incompletos` e usá-lo para o backfill real.
5. Aplicar migrações em cópia do banco e validar.

**Critério de verificação**
- `manage.py makemigrations --check --dry-run` → sem alterações.
- `PacienteForm` sem `telefone` ou sem `parentesco_responsavel` → inválido, com erro no campo.
- `UsuarioCriacaoForm` sem `telefone` → inválido.
- Cadastro/edição com telefone formatado → salva normalizado (ex.: `(43) 99999-9999`) e não quebra a edição.
- `listar_cadastros_incompletos` lista os 2 registros conhecidos antes da limpeza e nenhum depois.
- Suíte completa verde (as 7 falhas atuais devem desaparecer).
- Teste manual: criar paciente e usuário pelo sistema, conferir mensagens de campo obrigatório.

#### Item 1.2 — R2: busca de pacientes sem acento e sem caixa

**Arquivos afetados**
- `core/texto.py` (novo) — `normalizar_texto(valor)` com `unicodedata.normalize('NFKD')` + remoção de combining + `casefold()`.
- `pacientes/busca.py` — reutilizar `core.texto.normalizar_texto`; manter `pks_com_texto_normalizado` como API pública.
- `pacientes/views.py` — usar o helper na busca de pacientes; manter a busca por data.
- `prontuarios/views.py` — reutilizar o helper na busca de prontuários por nome do paciente.
- `pacientes/tests.py` — novos testes de busca.
- `prontuarios/tests.py` / `prontuarios/test_integracao.py` — teste de acento/caixa na busca de prontuários.

**Schema / migração**
- Nenhuma migração.

**Passos**
1. Extrair `normalizar_texto` para `core/texto.py` e importar em `pacientes/busca.py`.
2. Garantir que a busca compare `nome`, `cpf`, `nome_responsavel` e data de nascimento.
3. Adicionar testes com nomes acentuados: `José`, `Conceição`, `São`, `João`.
4. Validar que a busca respeita o escopo de `pacientes_visiveis` (profissional não vê paciente de outro).
5. Avaliar performance: para o volume atual (13 pacientes) o filtro em Python é aceitável; se o volume crescer, avaliar campo normalizado ou `unaccent` no PostgreSQL. Não implementar agora.

**Critério de verificação**
- `?q=jose` retorna “José”; `?q=JOSÉ` retorna; `?q=conceicao` retorna “Conceição”; `?q=SAO` retorna “São”.
- `?q=maria` não retorna “José”.
- Busca por CPF e nome do responsável continua funcionando.
- Busca por data `dd/mm/aaaa` e `aaaa-mm-dd` continua funcionando.
- Profissional não vê paciente sem vínculo em `lista_pacientes` nem em `todos_pacientes` (este último só mostra identificação básica).
- Testes de regressão verdes.

#### Item 1.3 — R4: somente administrador vincula paciente a profissional

**Arquivos afetados**
- `pacientes/forms.py` — manter `profissionais` em `Meta.exclude` para todos os perfis.
- `pacientes/admin.py` — manter `exclude = ['profissionais']` e `has_delete_permission = False`.
- `pacientes/views.py` — manter o único caminho de escrita do M2M em `decidir_solicitacao_vinculo`, protegido por `is_admin()`.
- `pacientes/urls.py` — manter as rotas de solicitação/decisão.
- `templates/pacientes/detalhe_paciente.html` / `form_paciente.html` — remover o bloco morto `{% if form.profissionais %}` se ele continuar sem efeito.
- `pacientes/test_acompanhamento.py`, `prontuarios/tests.py` — ampliar testes de regressão.
- `APRESENTACAO.md` — corrigir a descrição do fluxo (o cadastro não autoriza profissionais diretamente; o admin aprova a solicitação).

**Schema / migração**
- Nenhuma migração.

**Passos**
1. Confirmar que nenhum formulário/view/admin expõe o M2M `profissionais` para escrita.
2. Adicionar teste explícito: profissional não cria vínculo ao solicitar; admin aprova e o vínculo é criado; admin é o único que chama `decidir_solicitacao_vinculo`.
3. Testar que recepcionista e profissional recebem 403 nas rotas de decisão.
4. Documentar que “vincular” = aprovar solicitação; não há atribuição direta por profissional.

**Critério de verificação**
- Profissional solicita acompanhamento → `SolicitacaoVinculo` pendente, sem linha no M2M.
- Admin aprova → M2M criado, `decidido_por` e `decidido_em` preenchidos.
- Profissional/recepcionista tentam aprovar/recusar → 403.
- `PacienteForm(user=admin).fields` não contém `profissionais`.
- `PacienteAdmin.exclude` contém `profissionais`.
- Testes existentes de vínculo continuam verdes.

---

### Fase 2 — Autenticação, senhas e proteção de acesso (3 itens)

**Objetivo:** fechar o ciclo de senha inicial, proteger o login contra força bruta e aplicar a política de horário/rede para profissionais.

#### Item 2.1 — R3: troca de senha forçada no primeiro acesso + alteração no perfil

**Arquivos afetados**
- `usuarios/models.py` — `deve_trocar_senha = BooleanField(default=False)` e, opcionalmente, `senha_alterada_em = DateTimeField(null=True, blank=True)`.
- `usuarios/forms.py` — `TrocaSenhaObrigatoriaForm` (baseado em `PasswordChangeForm`/`SetPasswordForm`) e `RedefinirSenhaForm` para admin.
- `usuarios/views.py` — `alterar_senha`, `redefinir_senha` (admin), ajuste no `login_view` para redirecionar ao trocar senha.
- `usuarios/urls.py` — rotas `alterar_senha` e `redefinir_senha`.
- `usuarios/middleware.py` — `SenhaProvisoriaMiddleware` (ou extensão do middleware existente).
- `core/settings.py` — incluir middleware após `AuthenticationMiddleware`/`UsuarioAtivoMiddleware`.
- `templates/usuarios/alterar_senha.html` (novo), `templates/usuarios/redefinir_senha.html` (novo), `templates/usuarios/perfil.html`, `templates/usuarios/form_usuario.html`, `templates/base.html`.
- `usuarios/admin.py` — exibir `deve_trocar_senha` e ação de reset, se necessário.
- `usuarios/tests.py` — testes de fluxo.
- Migração: `usuarios/migrations/0004_usuario_deve_trocar_senha.py`.

**Schema / migração**
- Novo campo booleano `deve_trocar_senha` (default `False`).
- Campo opcional `senha_alterada_em`.
- Sem data migration: usuários existentes permanecem com `False`; novos usuários e resets do admin recebem `True`.

**Passos**
1. Criar o campo e a migração.
2. No `UsuarioCriacaoForm.save()`/view, marcar `deve_trocar_senha=True`.
3. Criar a view de alteração de senha usando `PasswordChangeForm`; ao salvar, `deve_trocar_senha=False`, `senha_alterada_em=now()` e `update_session_auth_hash`.
4. Criar middleware que, para usuário autenticado com a flag, redireciona para `alterar_senha`, exceto em `alterar_senha`, `logout`, `login`, static e media.
5. No login, se a flag estiver ativa, redirecionar para `alterar_senha` em vez do dashboard.
6. Adicionar no perfil um card “Alterar senha” (mesmo com a flag desligada).
7. Adicionar reset administrativo: admin define uma senha temporária e marca `deve_trocar_senha=True`; a senha temporária deve obedecer aos validadores do Django.
8. Opcional: comando `forcar_troca_senha --todos` para uma campanha de segurança; não executar por padrão.

**Critério de verificação**
- Admin cria usuário → `deve_trocar_senha=True`; login → redireciona para `alterar_senha`; dashboard/prontuários retornam redirect enquanto a flag estiver ativa.
- Após trocar a senha → flag `False`, sessão continua autenticada (`update_session_auth_hash`), dashboard acessível.
- Usuário existente com `False` não é forçado.
- Perfil permite alterar senha a qualquer momento; senha errada/fraca é rejeitada pelos validadores.
- Admin reseta senha → flag `True` e usuário é forçado a trocar no próximo login.
- Logout funciona mesmo com a flag ativa.
- Testes: `test_senha_provisoria_redireciona`, `test_troca_senha_limpa_flag`, `test_perfil_altera_senha`, `test_admin_reseta_senha`.

#### Item 2.2 — R9: proteção contra força bruta no login

**Arquivos afetados**
- `usuarios/models.py` — `TentativaAcesso` (bloqueio por usuário e por IP).
- `usuarios/seguranca.py` (novo) — extração de IP confiável, cálculo de bloqueio progressivo, mensagens.
- `usuarios/views.py` — integrar checagem/registro no `login_view`.
- `usuarios/forms.py` — mensagem genérica; não revelar existência de usuário.
- `usuarios/admin.py` — listar tentativas/bloqueios e ação “desbloquear”.
- `usuarios/management/commands/limpar_tentativas_login.py` (novo) — limpar registros antigos.
- `usuarios/urls.py` / `templates/usuarios/login.html` — mensagem de bloqueio com tempo restante.
- `core/settings.py` — limites e tempo de bloqueio.
- `usuarios/tests.py` — testes de bloqueio.
- Migração: `usuarios/migrations/0005_tentativaacesso.py`.

**Schema / migração**
- Modelo `TentativaAcesso`:
  - `escopo` (`usuario` ou `ip`), `identificador` (username normalizado ou IP), `falhas`, `bloqueado_ate`, `ultima_falha`, `criado_em`.
  - `UniqueConstraint(escopo, identificador)`.
- Sem dados sensíveis de senha; não armazenar a senha tentada.
- Índices por `escopo`/`identificador` e `bloqueado_ate`.

**Passos**
1. Definir política progressiva: 5 falhas → 15 min; 10 → 1 h; 15 → 24 h. Resetar ao sucesso.
2. No POST de login, calcular IP via `REMOTE_ADDR`; só usar `X-Forwarded-For` se `REMOTE_ADDR` estiver em proxies confiáveis.
3. Antes de autenticar, verificar bloqueio por usuário **e** por IP; se bloqueado, responder com mensagem genérica e tempo restante (sem revelar se o usuário existe).
4. Em falha, incrementar os dois escopos em transação; em sucesso, limpar o escopo do usuário e registrar sucesso.
5. Tratar usuário inativo com a mesma mensagem genérica; registrar evento, sem revelar o motivo.
6. Criar comando de limpeza e ação de admin para desbloquear.
7. Testar com relógio controlado (helper que recebe `agora`) para não depender de espera real.

**Critério de verificação**
- 5 senhas erradas → 6ª tentativa (mesmo com senha correta) bloqueada por 15 min.
- Após o tempo (mock), login correto funciona.
- Sucesso zera o contador do usuário.
- Falhas de um IP bloqueiam tentativas para outros usuários a partir do mesmo IP.
- Falhas contra um usuário bloqueiam tentativas desse usuário a partir de outro IP.
- Mensagem não distingue “usuário inexistente” de “senha errada”.
- Admin consegue desbloquear; comando limpa registros antigos.
- `check` e suíte verdes.

#### Item 2.3 — R8: acesso de profissionais em horário comercial e na rede local

**Arquivos afetados**
- `core/acesso.py` (novo) — `horario_comercial(agora)`, `ip_em_redes_permitidas(ip)`, `acesso_profissional_permitido(request)`.
- `usuarios/middleware.py` — `RestricaoAcessoProfissionalMiddleware`.
- `core/settings.py` — `ACESSO_PROFISSIONAL_*` e proxies confiáveis.
- `pacientes/permissoes.py` — `exigir_pode_gerar_relatorios` passa a considerar horário/rede (ou novo decorator).
- `prontuarios/views_relatorios.py` — aplicar a checagem também na geração do relatório (defesa em profundidade).
- `templates/usuarios/acesso_restrito.html` ou `templates/403.html` (novo).
- `.env.example` — documentar as variáveis.
- `usuarios/tests.py` / `prontuarios/test_acesso.py` — testes com `override_settings` e IP/horário fixos.

**Schema / migração**
- Nenhuma migração; configuração via settings/env.

**Passos**
1. Definir defaults: seg–sex, 08:00–18:00, `America/Sao_Paulo`; redes privadas (`127.0.0.1/32`, `::1/128`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`).
2. Implementar checagem de IP com `ipaddress.ip_network`; ignorar `X-Forwarded-For` por padrão.
3. Middleware: se usuário autenticado, ativo e `is_profissional()` e não `is_admin()`, bloquear fora do horário/rede com 403 e mensagem explicativa. Administradores e master isentos.
4. Não bloquear login/logout/static para que o usuário veja a mensagem; o acesso às áreas internas é bloqueado.
5. Aplicar a mesma checagem no início de `relatorios_prontuarios` e em qualquer geração de relatório.
6. Documentar a limitação de rede local (seção 4.1) e a necessidade de proxy confiável.
7. Testar com `agora` injetado, `REMOTE_ADDR` e `X-Forwarded-For` falsificado.

**Critério de verificação**
- Profissional, horário comercial, IP permitido → acessa dashboard/pacientes/relatórios.
- Profissional, fora do horário → 403 com mensagem; admin → 200.
- Profissional, IP fora da allowlist → 403; IP dentro → 200.
- `X-Forwarded-For` forjado sem proxy confiável não burla a checagem.
- Relatório fora do horário/rede → 403 mesmo que a URL seja chamada diretamente.
- Admin/master nunca é bloqueado.
- Testes com relógio fixo passam em qualquer horário de execução.

---

### Fase 3 — Prontuário: anexos e auditoria (2 itens)

**Objetivo:** permitir anexos clínicos com armazenamento privado e completar a trilha de auditoria exigida, incluindo os anexos.

#### Item 3.1 — R5: upload de anexos no prontuário

**Arquivos afetados**
- `prontuarios/models.py` — `AnexoProntuario`.
- `prontuarios/arquivos.py` (novo) — storage privado, validação de extensão/MIME/tamanho, nome seguro.
- `prontuarios/forms.py` — `AnexoProntuarioForm`.
- `prontuarios/views.py` — `upload_anexo`, `baixar_anexo`, `remover_anexo`.
- `prontuarios/urls.py` — rotas de upload/download/remoção.
- `templates/prontuarios/detalhe_prontuario.html` — lista de anexos, formulário de upload, botão de download/remoção.
- `templates/prontuarios/form_prontuario.html` — `enctype="multipart/form-data"` se o upload for embutido no formulário.
- `core/settings.py` — `PRIVATE_MEDIA_ROOT`, `ANEXO_MAX_BYTES`, tipos permitidos.
- `.gitignore` — ignorar `private_media/`.
- `prontuarios/test_anexos.py` (novo) — testes.
- Migração: `prontuarios/migrations/0006_anexoprontuario.py`.

**Schema / migração**
- Modelo `AnexoProntuario`:
  - `prontuario` FK `PROTECT`, `related_name='anexos'`.
  - `arquivo` `FileField(upload_to=...)` apontando para storage privado.
  - `nome_original`, `content_type`, `tamanho`, `hash_sha256` (opcional), `enviado_por` FK `PROTECT`, `criado_em`.
  - `ativo`/`removido_em`/`removido_por` para remoção lógica e preservação do histórico.
- `FileField` com `storage=PrivateFileStorage(location=PRIVATE_MEDIA_ROOT/...)`; **não** usar `MEDIA_ROOT` público.
- Migração depende de `prontuarios.0005_versaoprontuario` (aplicar primeiro).

**Passos**
1. Criar o storage privado e o `upload_to` que grava em `private_media/prontuarios/<paciente_id>/<uuid>.<ext>`.
2. Validar no form: tamanho ≤ 10 MB; extensões permitidas; MIME coerente; imagens verificadas com Pillow; PDF com assinatura `%PDF`; DOCX/ODT como ZIP.
3. Upload: POST, `transaction.atomic`, permissão de acesso clínico ao paciente; gravar `enviado_por`, `nome_original`, `tamanho`, hash.
4. Download: GET autenticado, `FileResponse(as_attachment=True)`, `Content-Disposition` com nome original, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`.
5. Remoção: lógica, com permissão do autor/admin; manter o arquivo para auditoria e marcar `ativo=False`.
6. Não expor `private_media` em `core/urls.py`; só o endpoint autenticado serve o arquivo.
7. Integrar com a auditoria (item 3.2): upload/remoção gera versão.

**Critério de verificação**
- Upload de PDF/JPG válido → 302, arquivo existe em `private_media`, registro criado, versão de auditoria criada.
- Upload > 10 MB, `.exe`, PDF falso ou imagem corrompida → form inválido, sem arquivo gravado.
- Profissional sem vínculo → 404; recepcionista → 403; admin → permitido.
- Download → 200 com `Content-Disposition: attachment` e nome original; acesso direto a `/media/...` ou `/private_media/...` → 404.
- Remoção → `ativo=False`, arquivo preservado, versão de auditoria registrada.
- Teste manual: abrir prontuário, anexar, baixar e remover.

#### Item 3.2 — R6: auditoria completa de alterações do prontuário

**Arquivos afetados**
- `prontuarios/models.py` — `VersaoProntuario` (novas ações `anexo_adicionado`/`anexo_removido`; manter imutabilidade).
- `prontuarios/auditoria.py` — `retrato()` inclui anexos ativos; `registrar_versao()` inalterado na API.
- `prontuarios/views.py` — garantir que criação, edição, upload e remoção chamem `registrar_versao` dentro de `transaction.atomic`.
- `prontuarios/migrations/0005_versaoprontuario.py` — **aplicar** no banco.
- `prontuarios/migrations/0007_alter_versaoprontuario_acao.py` — novas choices.
- `prontuarios/migrations/0008_backfill_versoes.py` (opcional) — baseline para prontuários existentes.
- `templates/prontuarios/detalhe_prontuario.html` — exibir histórico de versões (quem, quando, ação, motivo, antes/depois).
- `prontuarios/admin.py` — manter somente leitura; impedir edição fora do fluxo auditado.
- `prontuarios/test_auditoria.py` (novo) — testes.
- `prontuarios/tests.py` — ajustar testes existentes.

**Schema / migração**
- Aplicar `0005_versaoprontuario` (já existe, pendente).
- Alterar `choices` de `acao` para incluir anexos (migração sem impacto de dados).
- Backfill opcional: criar uma versão de `criacao` para cada prontuário existente usando o profissional e `data_criacao` como referência. Deve ser idempotente (não duplicar).
- Nenhum campo novo além das choices; `dados_anteriores`/`dados_novos` já são `JSONField`.

**Passos**
1. Aplicar `0005` em cópia do banco e validar a tabela.
2. Atualizar `retrato()` para incluir `Anexos` (id, nome, tamanho, enviado_por, criado_em).
3. Garantir que toda mutação passe por `registrar_versao`; não permitir `save()` direto em `Prontuario` fora dos serviços (revisar views/admin).
4. Exigir `motivo` na edição (já existe) e registrar `motivo` opcional em anexos.
5. Renderizar o histórico no detalhe do prontuário com diff legível; não expor dados a quem não tem acesso clínico.
6. Adicionar guarda contra `delete()` de prontuário/versão (versões já são imutáveis; prontuário pode ganhar `delete()` bloqueado).
7. Rodar backfill opcional e conferir contagem.

**Critério de verificação**
- Criar prontuário → 1 versão `criacao`, `alterado_por` correto, `dados_anteriores={}`, `dados_novos` com todos os campos.
- Editar → 1 versão `edicao`, `dados_anteriores` com valores antigos e `dados_novos` com novos; somente campos alterados aparecem no diff da UI.
- Editar sem mudança → nenhuma versão nova.
- Upload/remoção de anexo → versão correspondente com anexos no retrato.
- `VersaoProntuario.save()` com PK e `delete()` → `ValueError`.
- Admin não consegue editar prontuário pelo Django admin.
- Histórico aparece no detalhe com quem/quando/antes/depois.
- `showmigrations` mostra `0005` aplicada; `makemigrations --check` limpo.
- Teste manual: editar um registro e conferir a versão no detalhe.

---

### Fase 4 — Relatórios (1 item)

**Objetivo:** entregar relatório individual por paciente, em PDF e Word, com identidade visual da entidade, escopo correto por vínculo e seleção de múltiplos profissionais.

#### Item 4.1 — R7: relatórios PDF/Word com cabeçalho, escopo e multi-profissional

**Arquivos afetados**
- `prontuarios/views_relatorios.py` — reescrever a view e o form.
- `prontuarios/relatorios.py` (novo) — builders de PDF e DOCX.
- `prontuarios/forms_relatorios.py` (novo) — `FiltroRelatorio` com `ModelMultipleChoiceField`.
- `templates/prontuarios/relatorios.html` — formulário com paciente, período, profissionais (múltiplos) e formato.
- `core/settings.py` / `.env.example` — dados da entidade: `ENTIDADE_NOME`, `ENTIDADE_CNPJ`, `ENTIDADE_ENDERECO`, `ENTIDADE_TELEFONE`, `ENTIDADE_EMAIL`, `ENTIDADE_LOGO`.
- `static/img/logo_download.png` — logo existente; usar caminho configurável.
- `prontuarios/test_relatorios.py` (novo) — substituir/ampliar `test_integracao.py`.
- `APRESENTACAO.md` — atualizar a lista de formatos e o escopo.
- `requirements.txt` — remover `odfpy` se não houver outro uso.
- **Sem migração** (dados da entidade via settings; se no futuro forem editáveis, criar app/configuração própria).

**Schema / migração**
- Nenhuma migração nesta fase.
- `paciente` continua `ForeignKey`; nenhuma mudança de schema.
- Se a ONG quiser editar os dados da entidade pelo sistema, será necessário um modelo singleton (`ConfiguracaoEntidade`) e migração; fica como decisão futura.

**Passos**
1. `FiltroRelatorio`:
   - `paciente = ModelChoiceField(required=True, queryset=pacientes_visiveis(user).filter(prontuarios__isnull=False).distinct())`.
   - `profissional = ModelMultipleChoiceField(required=False, queryset=...)`, limitado a profissionais ativos que tenham registros nos pacientes visíveis.
   - `inicio`/`fim` opcionais; validar `inicio <= fim`.
   - `formato` com apenas `pdf` e `docx`.
2. Para profissional, o queryset de pacientes já é restrito por `pacientes_visiveis`; para admin, todos os atendidos. Nunca oferecer “todos os pacientes”.
3. Filtrar registros por paciente, período e `profissional__in` selecionados.
4. PDF:
   - `BaseDocTemplate` com cabeçalho em todas as páginas: logo, nome/CNPJ/endereço/telefone/e-mail da entidade, título e paciente.
   - Bloco de identificação do paciente (nome, nascimento, idade, sexo, responsável, telefone).
   - Registros agrupados por data, com profissional, tipo, evoluções, conduta, próxima consulta e observações.
   - Rodapé com “Documento confidencial”, data/hora de geração e página X/Y.
   - Tratar logo ausente sem quebrar.
5. DOCX:
   - Cabeçalho da seção com logo e dados da entidade.
   - Título, identificação do paciente, tabela/parágrafos dos registros.
   - Rodapé com confidencialidade e página (campo de paginação do Word).
6. Nome do arquivo: `relatorio_<slug-do-paciente>_<AAAAMMDD>.<ext>`; sanitizar.
7. Remover os caminhos CSV/ODT e os testes correspondentes; atualizar `APRESENTACAO.md`.
8. Aplicar a checagem de R8 no início da view (quando implementada).

**Critério de verificação**
- Sem `paciente` → formulário inválido; nenhum arquivo gerado.
- Paciente sem prontuário → não aparece no select e POST manipulado é rejeitado.
- Profissional tenta paciente não vinculado → erro de formulário/404, sem dados.
- Admin seleciona paciente de qualquer profissional → funciona.
- Selecionar 2 profissionais → relatório contém registros dos dois e não contém registros de um terceiro não selecionado.
- PDF começa com `%PDF`; DOCX é ZIP válido; ambos contêm nome da entidade, logo (relação de imagem no DOCX) e nome do paciente.
- PDF/DOCX não contêm “SEGREDO_OCULTO” de paciente fora do escopo.
- Não existe opção “todos” no formulário/template.
- Formatos CSV/ODT não aparecem mais na interface.
- Teste manual: abrir PDF e Word no computador da ONG e conferir cabeçalho/logo.

---

### Fase 5 — Aniversários e parceiros (2 itens)

**Objetivo:** entregar o lembrete de aniversário por WhatsApp Web (click-to-chat) e o cadastro de parceiros, base para o financeiro.

#### Item 5.1 — R10: lembrete de aniversário via WhatsApp Web

**Arquivos afetados**
- `pacientes/models.py` — `RegistroLembreteAniversario`.
- `pacientes/whatsapp.py` (novo) — normalização de telefone, montagem de link e mensagem.
- `pacientes/views.py` — dashboard com link; nova view `aniversarios` e ação `registrar_lembrete`.
- `pacientes/urls.py` — rotas.
- `templates/pacientes/dashboard.html` — botão “Abrir WhatsApp” e “Marcar como enviado”.
- `templates/pacientes/aniversarios.html` (novo) — lista da semana/próximos 30 dias, com filtros.
- `core/settings.py` / `.env.example` — `WHATSAPP_MENSAGEM_ANIVERSARIO`.
- `pacientes/test_aniversarios.py` (novo) — testes.
- Migração: `pacientes/migrations/0009_registro_lembrete_aniversario.py` (nome descritivo; o número será o próximo livre).

**Schema / migração**
- Modelo `RegistroLembreteAniversario`:
  - `paciente` FK `PROTECT`.
  - `ano` `PositiveSmallIntegerField`.
  - `canal` choices (`whatsapp`).
  - `telefone_usado` `CharField`.
  - `enviado_por` FK `PROTECT`.
  - `enviado_em` `DateTimeField(auto_now_add=True)`.
  - `observacao` `TextField(blank=True)`.
  - `UniqueConstraint(paciente, ano, canal)` para não duplicar o registro no mesmo ano.
- Sem armazenar conteúdo da conversa; apenas o registro do lembrete.

**Passos**
1. Normalizar telefone: remover não dígitos, remover zeros à esquerda, adicionar `55` quando necessário; aceitar 10/11 dígitos (DDD + número) e 12/13 com país; retornar `None` se inválido.
2. Escolher destinatário: `telefone_responsavel` primeiro; se vazio, `telefone`. Exibir no card quem receberá.
3. Montar `https://wa.me/<numero>?text=<mensagem urlencoded>`; mensagem com `{nome}`, `{idade}`, `{entidade}`.
4. Dashboard: aniversariantes da semana com link `target="_blank" rel="noopener noreferrer"`; se telefone inválido, mostrar aviso e não renderizar link.
5. Botão “Marcar como enviado” via POST (CSRF) cria `RegistroLembreteAniversario`; se já existir, mostra “já registrado”.
6. Página de aniversários com filtro de período (7/30 dias) e escopo `pacientes_visiveis`.
7. Não automatizar envio; documentar a alternativa oficial (Cloud API) na seção 4.1.

**Critério de verificação**
- Telefone `(43) 99999-9999` → `5543999999999`; telefone com `55` não duplica; telefone inválido → sem link.
- Link contém `https://wa.me/55...` e mensagem urlencoded com o nome do paciente.
- Dashboard mostra link apenas para pacientes com telefone válido e visíveis ao usuário.
- “Marcar como enviado” cria 1 registro; segundo clique não duplica; registro aparece como enviado.
- Profissional vê apenas seus pacientes; admin vê todos.
- Nenhum envio automático é feito pelo servidor.
- Teste manual: clicar no link e conferir a mensagem no WhatsApp Web.

#### Item 5.2 — R11a: módulo de parceiros

**Arquivos afetados**
- Novo app `parceiros/`:
  - `__init__.py`, `apps.py`, `models.py`, `forms.py`, `views.py`, `urls.py`, `admin.py`, `migrations/0001_initial.py`.
- `core/settings.py` — `INSTALLED_APPS`.
- `core/urls.py` — incluir rotas.
- `templates/base.html` — menu “Parceiros” para admin.
- `templates/parceiros/lista_parceiros.html`, `form_parceiro.html`, `detalhe_parceiro.html` (novos).
- `core/texto.py` — reutilizar busca sem acento/caixa.
- `parceiros/tests.py` (novo).
- Migração: `parceiros/migrations/0001_initial.py`.

**Schema / migração**
- Modelo `Parceiro`:
  - `nome` (obrigatório), `tipo` (`empresa`, `instituto`, `pessoa`, `governo`, `outro`).
  - `documento` (CNPJ/CPF, opcional; único quando preenchido).
  - `contato_responsavel`, `telefone`, `email`, `endereco`, `site`.
  - `ativo` (default `True`), `observacoes`, `criado_em`, `atualizado_em`.
- Sem FK para financeiro ainda; o vínculo virá no item 6.1 (`Contribuicao.parceiro` e `Projeto.parceiros`).
- Migração inicial do app.

**Passos**
1. Criar o app e o modelo; rodar `makemigrations`.
2. CRUD administrativo: listar, buscar, filtrar por tipo/ativo, criar, editar, desativar (soft delete).
3. Permissões: somente `is_admin()` (master/admin) para ver e escrever; demais perfis recebem 403/redirect.
4. Validar documento quando informado (CPF/CNPJ), e-mail e telefone; não exigir documento.
5. Reutilizar a busca sem acento/caixa.
6. Menu e breadcrumbs.
7. Preparar o detalhe para, na fase 6, listar contribuições/projetos vinculados.

**Critério de verificação**
- Admin cria/edita/desativa parceiro; lista mostra ativos e filtro “inativos”.
- Profissional/recepcionista → 403 em todas as rotas.
- Busca `?q=joao` encontra “João”; `?q=JOAO` também.
- Documento duplicado → erro de validação.
- Desativar não apaga histórico; parceiro inativo não aparece no select de contribuições futuras.
- `makemigrations --check` limpo; testes verdes.

---

### Fase 6 — Financeiro básico (1 item)

**Objetivo:** registrar contribuições, despesas e custo por projeto, com acesso restrito e valores conferíveis.

#### Item 6.1 — R11b: contribuições, despesas e custo por projeto

**Arquivos afetados**
- Novo app `financeiro/`:
  - `__init__.py`, `apps.py`, `models.py`, `forms.py`, `views.py`, `urls.py`, `admin.py`, `services.py`, `migrations/0001_initial.py`.
- `core/settings.py` — `INSTALLED_APPS`.
- `core/urls.py` — incluir rotas.
- `templates/base.html` — menu “Financeiro” para admin.
- `templates/financeiro/` — dashboard, projetos, contribuições, despesas.
- `core/arquivos.py` ou reutilização de `prontuarios/arquivos.py` — comprovantes privados.
- `financeiro/tests.py` (novo).
- Migração: `financeiro/migrations/0001_initial.py` (depende de `parceiros.0001` e do usuário swappable).

**Schema / migração**
- `Projeto`:
  - `nome`, `descricao`, `data_inicio`, `data_fim`, `orcamento_previsto` (`DecimalField(max_digits=12, decimal_places=2)`), `status` (`planejado`, `ativo`, `encerrado`), `parceiros` M2M (`parceiros.Parceiro`, blank), `ativo`, timestamps.
- `Contribuicao`:
  - `parceiro` FK `PROTECT` (null/blank), `doador_nome` (para doador sem parceiro), `projeto` FK `PROTECT` (null/blank), `valor` (`DecimalField`, `MinValueValidator(0.01)`), `data`, `forma_pagamento` (`pix`, `transferencia`, `dinheiro`, `cartao`, `outro`), `status` (`previsto`, `recebido`, `cancelado`), `recorrente`, `observacoes`, `comprovante` (FileField privado, opcional), `criado_por`, timestamps.
- `Despesa`:
  - `descricao`, `categoria` (choices: `pessoal`, `material`, `servicos`, `infraestrutura`, `transporte`, `outros`), `projeto` FK `PROTECT` (null/blank), `fornecedor`, `valor`, `data`, `forma_pagamento`, `observacoes`, `comprovante` privado, `criado_por`, timestamps.
- Índices em `data`, `projeto`, `status` e `parceiro`.
- `on_delete=PROTECT` em projeto/parceiro para não apagar histórico financeiro.
- Migração inicial do app.

**Passos**
1. Criar models e migração; garantir dependência de `parceiros`.
2. CRUD de projetos, contribuições e despesas; formulários com validação de valor > 0 e datas coerentes.
3. Permissões: somente admin/master.
4. Dashboard:
   - Total de contribuições recebidas no período.
   - Total de despesas no período.
   - Saldo.
   - Custo por projeto = soma das despesas alocadas ao projeto.
   - Contribuições por projeto e saldo por projeto.
   - **Calcular com agregações separadas** (`Sum` de despesas e `Sum` de contribuições em queries distintas) para não multiplicar valores por joins.
5. Filtros por período, projeto, parceiro, status e categoria.
6. Comprovantes: storage privado + download autenticado, mesma política de R5.
7. Registrar `criado_por`; não implementar auditoria completa de alterações financeiras nesta fase (pendência futura).
8. Preparar exports futuros; não incluir no escopo atual.

**Critério de verificação**
- Admin cria projeto, 2 despesas (100 + 50) e 1 contribuição (500) → custo do projeto = 150; contribuições = 500; saldo = 350.
- Contribuição/despesa sem projeto aparece em “sem projeto” e não entra no custo por projeto.
- Filtros por período/projeto/parceiro retornam os totais corretos.
- Profissional/recepcionista → 403 em todas as rotas.
- Comprovante baixado apenas por admin; URL direta não funciona.
- Excluir projeto/parceiro com lançamentos → bloqueado (`ProtectedError`).
- `makemigrations --check` limpo; suíte verde; teste manual do dashboard.

---

## 6. Ordem, dependências e entregáveis

| Fase | Itens | Depende de | Entregável ao final |
|---|---|---|---|
| 1 | R1, R2, R4 | Nada (corrige base atual) | Cadastro obrigatório, busca tolerante, vínculo auditável e suíte verde |
| 2 | R3, R9, R8 | Fase 1 (usuários e perfis estáveis) | Senha inicial forçada, login protegido, política de horário/rede |
| 3 | R5, R6 | Fase 1 (paciente/prontuário) | Anexos privados e trilha de auditoria completa |
| 4 | R7 | Fases 1 e 3 (dados e prontuário estáveis) | Relatórios PDF/DOCX individuais, com logo e escopo correto |
| 5 | R10, R11a | Fase 1 (telefone) | Lembrete de aniversário e cadastro de parceiros |
| 6 | R11b | Fase 5 (parceiros) | Contribuições, despesas e custo por projeto |

**Por que essa ordem:**
- R1/R2/R4 primeiro porque todos os fluxos dependem de paciente/usuário consistentes.
- R3/R9/R8 juntos porque compartilham login, sessão, middleware e perfis.
- R5 antes de R6 porque a auditoria precisa cobrir anexos.
- R7 depois do prontuário estável para não retrabalhar formato/escopo.
- R10 depende do telefone obrigatório (R1) e da lista de pacientes.
- R11b depende de parceiros (R11a) para vincular contribuições.

---

## 7. Critérios globais de conclusão

Uma fase só é considerada concluída quando:

1. `manage.py check` → sem issues.
2. `manage.py makemigrations --check --dry-run` → sem alterações.
3. `manage.py test` → **0 falhas**.
4. Migrações aplicadas em uma **cópia** de `db.sqlite3` e, depois, no banco alvo.
5. Smoke test manual do fluxo principal da fase.
6. Nenhum dado sensível em log, URL pública ou `media/` público.
7. Documentação afetada atualizada (`APRESENTACAO.md`, `.env.example`, este plano).
8. Para produção: `check --deploy` sem avisos críticos, HTTPS, `DEBUG=False`, `SECRET_KEY` forte, `ALLOWED_HOSTS` fechado e backup testado (backup é pendência à parte).

**Antes de qualquer migração em banco real:** fazer backup do `db.sqlite3`/PostgreSQL e testar a restauração. O backup automático está fora do escopo, mas o backup manual pré-migração é obrigatório.

---

## 8. Riscos e cuidados

| Risco | Mitigação |
|---|---|
| Dados clínicos sensíveis (LGPD) | Acesso por vínculo, storage privado para anexos, downloads autenticados, logs sem conteúdo clínico |
| Restrição por rede local dar falsa segurança | Ler seção 4.1; usar on-prem/VPN ou assumir explicitamente a limitação |
| Bloqueio de login virar DoS | Limites progressivos, desbloqueio administrativo, monitoramento, não bloquear IPs compartilhados por tempo excessivo sem aviso |
| Upload malicioso | Extensão/MIME/tamanho, verificação de assinatura, storage fora do webroot, `Content-Disposition: attachment`, `nosniff`; antivírus é pendência |
| Relatórios grandes | Escopo individual por paciente; gerar em memória é aceitável para o volume atual; monitorar |
| Migração com registros incompletos | Listar e corrigir telefones/parentescos antes de exigir o campo em produção; não inventar dados |
| Financeiro sem auditoria completa | Registrar `criado_por`/timestamps e proteger exclusões; auditoria financeira completa fica para fase futura |
| Dependências sem lock | Pinar versões em `requirements.txt` ou adotar `pip-tools`/`uv` em fase de infraestrutura |
| Testes de horário instáveis | Injetar `agora` nos helpers; não depender do relógio real da máquina |

---

## 9. Pendências registradas (fora desta implementação)

| Pendência | Decisão necessária | Impacto |
|---|---|---|
| **Google Forms** | Integrar? Em qual direção? Quais campos? Autenticação? LGPD? | Pode afetar cadastro de pacientes e consentimento |
| **Backup** | Frequência, retenção, offsite, criptografia, teste de restauração | Obrigatório antes de produção; hoje é manual em `backups/` |
| **Hospedagem** | On-premise vs cloud/VPS, domínio, HTTPS, PostgreSQL, volume privado | Define se R8 é viável como pedido e onde R5 armazena arquivos |
| **Rede local (R8)** | On-premise, VPN, IP fixo ou remover a restrição | Ver seção 4.1 |
| **WhatsApp (R10)** | Click-to-chat (`wa.me`) ou Cloud API oficial | Ver seção 4.1; automático via WhatsApp Web não é recomendado |
| **Formatos de relatório (R7)** | Confirmar somente PDF + DOCX (remover CSV/ODT) | Afeta testes, interface e `APRESENTACAO.md` |
| **Horário comercial (R8)** | Confirmar 08:00–18:00 seg–sex e tratamento de feriados | Pode bloquear profissionais em feriados |
| **Acesso financeiro (R11)** | Resolvido: admin/master e recepção têm CRUD completo | A recepção pode consultar, lançar, editar e cancelar projetos, contribuições e despesas |
| **Anexos (R5)** | Confirmar limite de 10 MB, tipos permitidos e política de retenção | Afeta armazenamento e LGPD |
| **Dados da entidade (R7)** | Fornecer CNPJ, endereço, telefone, e-mail e logo oficial | Cabeçalho do relatório |
| **Backfill R1** | Fornecer telefone/parentesco reais para os registros incompletos | Sem isso, cadastros antigos continuam incompletos |
| **Usuários existentes (R3)** | Definir se todos devem trocar senha no próximo acesso ou só novos usuários | Política de segurança |

---

## 10. Resumo do que será alterado por fase (visão de migrations)

| Fase | Migrações previstas |
|---|---|
| 1 | `usuarios/0003_alter_usuario_telefone`; `pacientes/0008_alter_paciente_telefone_alter_paciente_parentesco_responsavel` |
| 2 | `usuarios/0004_usuario_deve_trocar_senha`; `usuarios/0005_tentativaacesso` |
| 3 | `prontuarios/0005` (aplicar existente); `prontuarios/0006_anexoprontuario`; `prontuarios/0007_alter_versaoprontuario_acao`; `0008_backfill_versoes` (opcional) |
| 4 | Nenhuma |
| 5 | `pacientes/0009_registro_lembrete_aniversario`; `parceiros/0001_initial` |
| 6 | `financeiro/0001_initial` |

> Os nomes exatos das migrações geradas automaticamente podem variar; o importante é a ordem e a revisão do conteúdo antes de aplicar.
