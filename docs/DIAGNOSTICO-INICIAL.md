# Relatório de Revisão Técnica e Diagnóstico
## Sistema de Gestão — Associação DownLoAd

**Data da análise:** 23/10/2026  
**Escopo:** revisão estática e comportamental do código, banco local de demonstração, templates, testes, backups e configuração.  
**Natureza:** diagnóstico. Nenhum arquivo de implementação foi alterado, nenhuma migração foi executada e nenhuma operação destrutiva foi realizada.  
**Confidencialidade:** documento interno. Nenhuma senha, token ou chave é reproduzida neste relatório.

---

## A. Resumo executivo

O sistema é um **protótipo funcional e bem organizado** para o fluxo central da ONG: cadastro de pacientes, vínculo com profissionais, prontuário eletrônico, histórico e relatórios. A separação em apps, o uso de um usuário customizado, as regras de visibilidade por paciente e a proteção contra exclusão de histórico mostram uma base acima da média para um trabalho acadêmico.

O sistema **não está pronto para uso em produção com dados reais de saúde**. Os bloqueios principais não são de interface, mas de **segurança, privacidade, auditoria, backup e operação**.

### Situação dos 25 requisitos consolidados

| Situação | Quantidade |
|---|---:|
| Implementado | 2 |
| Implementado com problemas | 5 |
| Parcialmente implementado | 9 |
| Não implementado | 6 |
| Não foi possível verificar | 3 |
| **Total** | **25** |

### Principais riscos identificados

1. **A recepção consegue exportar todo o conteúdo clínico** em CSV, PDF, DOCX e ODT, embora seja bloqueada de acessar prontuários pela interface. Isso esvazia o controle de sigilo.
2. **Todas as 7 contas do banco local usam a mesma senha de demonstração**, documentada em texto claro no script de carga, e **2 contas são superusuárias**. Se o banco ou o pacote atual for usado como está, o sistema está comprometido.
3. **A configuração padrão é insegura para produção**: `DEBUG` padrão `True`, `SECRET_KEY` de fallback, `.env` presente sem `.gitignore`, sem HTTPS/HSTS/cookies seguros.
4. **Não há auditoria nem versionamento de prontuários**, e o Django admin permite excluir registros clínicos. O histórico existente mostra apenas “última atualização”, não o que mudou, por quem ou por quê.
5. **Backups são cópias manuais dentro do projeto**, sem criptografia, agenda, retenção, cópia externa ou teste de restauração.
6. **Fotos de pacientes ficam em `/media/` sem controle de acesso**; hoje a pasta está vazia, mas o risco se materializa no primeiro upload.
7. **Qualquer profissional pode se auto-vincular a qualquer paciente**, inclusive arquivado, e passar a ver todo o histórico. Isso contraria diretamente o item 6 de Lucas e o item 5 de Murylo, que pedem aprovação administrativa.
8. **Não há troca ou recuperação de senha**, proteção contra força bruta, MFA ou timeout de sessão.
9. **A implantação não está preparada**: não há servidor WSGI, configuração de arquivos estáticos/mídia, PostgreSQL obrigatório, HTTPS, monitoramento ou pipeline.
10. **Dependências externas de CDN, Google Fonts e ViaCEP** impedem o funcionamento pleno em rede local/offline e criam exposição de dados a terceiros.

### Veredito

- **Go** para demonstração controlada, com dados fictícios e ambiente isolado.
- **No-Go** para produção enquanto os achados críticos C-01 a C-06 e os altos A-01 a A-04 não forem corrigidos.

### Método e limitações

- Foram analisados settings, URLs, models, forms, views, permissões, templates, JavaScript, migrações, testes, backups, metadados do banco e documentação disponível.
- Foram executados **37 testes descobertos**: **35 passaram** e **2 falharam por erro de ambiente** (`reportlab` ausente no ambiente adaptado), não por falha funcional comprovada. PDF/DOCX/ODF não puderam ser validados de ponta a ponta.
- O `.venv` documentado está quebrado: `pyvenv.cfg` aponta para `C:\Users\Paulo\...\Python310`, inexistente nesta máquina. Os testes foram executados com Python 3.15 + Django 6.1.1 em uma pasta isolada (`tmp/review-deps`), o que **não é o ambiente declarado do projeto**.
- Nenhuma dependência foi instalada no `.venv` nem alterou-se `requirements.txt`, settings, migrações, templates ou banco. Os artefatos de análise em `tmp/review-deps` e `%TEMP%\opencode` não fazem parte da aplicação.
- Não há ata textual completa de Lucas/Murylo no repositório. A matriz usa os requisitos formais **RF01–RF11** e **RNF01–RNF10**, documentados em `tmp/pdfs/requisitos_7.png` e `requisitos_8.png`, e os temas de reunião consolidados nesta análise. **M02 corresponde ao item 6 de Lucas e ao item 5 de Murylo.**
- Não foram realizados testes de carga, testes em PostgreSQL, teste de restauração de backup ou pentest.

---

## B. Arquitetura e tecnologias

### B.1 Stack identificada

| Camada | Implementação |
|---|---|
| Backend | Django 5.2.17 no `.venv`; Python 3.10.6 declarado |
| Apps | `core`, `usuarios`, `pacientes`, `prontuarios` |
| Banco | SQLite por padrão (`db.sqlite3`); PostgreSQL opcional via `DATABASE_URL` |
| Autenticação | Sessão Django; `Usuario(AbstractUser)` com perfis `master`, `admin`, `profissional`, `recepcionista` |
| Autorização | Métodos de perfil + M2M `Paciente.profissionais` + funções em `pacientes/permissoes.py` |
| Frontend | Templates Django, Bootstrap 5.3.3 via CDN, Bootstrap Icons, Google Fonts, CSS/JS próprios |
| Relatórios | `reportlab` (PDF), `python-docx` (DOCX), `odfpy` (ODT), `csv` da stdlib |
| Imagens | `Pillow` + `ImageField` para foto do paciente |
| Admin | Django admin habilitado em `/admin/`; modelos registrados |
| Mídia | `/media/` local, servida por `static()` somente com `DEBUG=True` |
| Deploy | Sem Docker, Procfile, CI, README, Gunicorn/WhiteNoise ou settings de produção |

### B.2 Fluxo de requisição

```text
Requisição
  → SecurityMiddleware
  → SessionMiddleware
  → CommonMiddleware
  → CsrfViewMiddleware
  → AuthenticationMiddleware
  → UsuarioAtivoMiddleware
  → View (@login_required)
  → Regras de perfil/paciente (pacientes/permissoes.py)
  → ORM
  → Template ou relatório
```

### B.3 Pontos fortes da arquitetura

- Apps com responsabilidades razoavelmente separadas.
- Usuário customizado desde a primeira migração, sem dependência de perfil externo.
- Função central `pacientes_visiveis()` evita duplicação de regras em várias views.
- Uso de `PROTECT` em `Prontuario.paciente` e `Prontuario.profissional`.
- Arquivamento em vez de exclusão de pacientes; `PacienteAdmin` bloqueia exclusão.
- CSRF habilitado; logout via POST; validação de `next` no login.
- Validações de CPF, CEP, data futura e injeção de CSV.
- Relatórios com `Cache-Control: private, no-store`.

### B.4 Limitações arquiteturais

- Regras de perfil codificadas em métodos (`is_admin`, `is_profissional` etc.), sem grupos/permissões Django.
- `ativo` e `is_active` coexistem como duas fontes de verdade.
- Não há camada de serviço/domínio; regras críticas ficam nas views.
- Não há API, fila, tarefas agendadas ou armazenamento de objetos.
- Não há separação de settings por ambiente (`base/dev/prod`).
- Não há observabilidade: logs estruturados, métricas, tracing ou alertas.

---

## C. Code review por severidade

### C.1 Crítico

#### C-01 — Recepção exporta dados clínicos completos

**Evidências:**
- `pacientes/permissoes.py:25-27`: `pode_gerar_relatorios()` inclui `is_recepcionista()`.
- `prontuarios/views_relatorios.py:51-64`: a view valida apenas `exigir_pode_gerar_relatorios()` e consulta `Prontuario` de todos os pacientes visíveis.
- `prontuarios/test_integracao.py:40-43`: o próprio teste exige status 200 para a recepção em PDF, CSV, DOCX e ODF.
- `prontuarios/tests.py:26-34`: a recepção é bloqueada nas rotas de prontuário e não vê campos clínicos no detalhe do paciente.
- `templates/base.html:63-68`: o menu da recepção exibe “Relatórios”.

**Impacto:** vazamento de diagnóstico, evolução, conduta e observações de crianças/adolescentes para um perfil administrativo. É uma inconsistência direta com o RNF02 e com o discurso de que “a recepção não vê dados clínicos”. Risco LGPD alto.

**Recomendação:** remover a recepção de `pode_gerar_relatorios()`; criar, se necessário, um relatório administrativo separado, sem campos clínicos; exigir seleção de paciente; registrar exportações em auditoria; adicionar teste 403 para recepção.

---

#### C-02 — Credenciais de demonstração compartilhadas e superusuários

**Evidências:**
- `scratch/populate_db.py:14`: senha única de demonstração em texto claro.
- `scratch/populate_db.py:16-40`: todos os usuários recebem a mesma senha; `master` e `admin` são `is_staff=True` e `is_superuser=True`.
- `scratch/populate_db.py:162`: o script imprime a senha no terminal.
- Banco local: 7 usuários; todos autenticam com a senha de demonstração; 2 são superusuários.
- `APRESENTACAO.md:16-17`: orienta usar as contas existentes.

**Impacto:** qualquer pessoa com acesso ao pacote, ao banco ou ao script conhece a credencial de todas as contas, incluindo dois superusuários com acesso ao Django admin. Se o banco for reutilizado em produção, o comprometimento é total.

**Recomendação:** rotacionar todas as senhas; remover usuários e dados de demonstração do ambiente real; exigir senhas únicas e fortes; forçar troca no primeiro acesso; excluir `scratch/` do artefato de deploy; adicionar `.gitignore` e secret scanning; nunca versionar `db.sqlite3`.

---

#### C-03 — Configuração padrão insegura para produção

**Evidências:**
- `core/settings.py:9`: `SECRET_KEY` com fallback `django-insecure-fallback`.
- `core/settings.py:11`: `DEBUG` assume `True` se a variável não existir.
- `core/settings.py:13`: `ALLOWED_HOSTS` padrão restrito a localhost.
- `.env` presente no diretório do projeto; não há `.gitignore`.
- `manage.py check --deploy` acusou **W004** (sem HSTS), **W008** (sem SSL redirect), **W009** (SECRET_KEY insegura), **W012** (session cookie sem Secure), **W016** (CSRF cookie sem Secure) e **W018** (DEBUG=True).
- `core/urls.py:11`: mídia servida por `static()`.

**Impacto:** em produção, mensagens de erro e settings podem vazar; cookies podem trafegar sem HTTPS; a chave secreta pode ser conhecida; sessões e CSRF ficam vulneráveis a interceptação.

**Recomendação:** separar settings por ambiente; `DEBUG=False` obrigatório em produção; `SECRET_KEY` forte e rotacionada, vinda de secret manager; `SECURE_SSL_REDIRECT=True`; HSTS; `SESSION_COOKIE_SECURE=True`; `CSRF_COOKIE_SECURE=True`; `SECURE_PROXY_SSL_HEADER` se houver proxy; `ALLOWED_HOSTS` explícito; remover `.env` do artefato e do histórico; checklist de deploy.

---

#### C-04 — Ausência de auditoria/versionamento e exclusão de prontuários no admin

**Evidências:**
- `prontuarios/models.py:49-51`: apenas `data_criacao` e `data_atualizacao`.
- `prontuarios/admin.py:5-11`: não há `has_delete_permission`; superusuários podem excluir prontuários pelo Django admin.
- `prontuarios/views.py:45-64`: admin pode editar qualquer registro, sem motivo, diff ou versão.
- Banco local: 0 registros no admin log; não existe tabela de auditoria da aplicação.
- `APRESENTACAO.md:47`: reconhece que faltam versões das edições.

**Impacto:** alterações e exclusões clínicas podem ocorrer sem rastro. Não é possível saber quem alterou, quando, o que mudou ou por quê. Isso afeta integridade, defesa em incidentes e LGPD.

**Recomendação:** criar modelo append-only de versões/auditoria com usuário, data/hora, IP, ação, valores anteriores/novos e motivo; soft delete; bloquear exclusão física no admin; manter retenção e legal hold; testar edição, exclusão e restauração.

---

#### C-05 — Backups manuais, sem criptografia, offsite ou teste de restauração

**Evidências:**
- `backups/` contém `db.sqlite3.*.bak` e uma pasta com `codigo.zip` + `db.sqlite3`.
- `APRESENTACAO.md:60` e `:71`: backup automático e teste de restauração pendentes.
- Não há script, cron, Celery, política de retenção ou storage externo.
- Os arquivos contêm dados de pacientes e hashes de senha.

**Impacto:** perda de dados em falha de disco/ransomware; vazamento por cópia esquecida no projeto; impossibilidade de restauração confiável; descumprimento de LGPD.

**Recomendação:** backup automático diário, criptografado, com cópia offsite e versionamento; retenção definida; teste de restauração mensal em ambiente isolado; acesso restrito e auditado; RPO/RTO documentados; separar do diretório web.

---

#### C-06 — Fotos de pacientes em mídia pública e sem validação

**Evidências:**
- `pacientes/models.py:29`: `ImageField(upload_to='pacientes/fotos/')`.
- `core/urls.py:11`: `/media/` servido por `static()`.
- `core/settings.py:101-102`: `MEDIA_URL` e `MEDIA_ROOT` locais.
- `templates/pacientes/detalhe_paciente.html:51-52` e `templates/pacientes/lista_pacientes.html:39-43`: usam `{{ paciente.foto.url }}` diretamente.
- `media/` está vazia hoje.

**Impacto:** qualquer pessoa com a URL do arquivo acessa a foto, sem login ou vínculo com o paciente. Fotos de crianças são dados sensíveis. Não há limite de tamanho/dimensão, o que também permite abuso de armazenamento.

**Recomendação:** servir mídia por view autenticada com verificação de permissão; usar storage privado/signed URLs; nunca expor `/media/` diretamente; validar tamanho, tipo real e dimensões; remover EXIF; gerar miniaturas; testar 403/404.

---

### C.2 Alto

#### A-01 — Profissional se auto-vincula sem aprovação e acessa pacientes arquivados

**Evidências:**
- `pacientes/views.py:84-92`: `adicionar_meu_paciente()` usa `get_object_or_404(Paciente, pk=pk)`, sem filtro de `ativo` e sem aprovação.
- `APRESENTACAO.md:17`, `:29` e `:91`: documenta o auto-vínculo “sem aprovação administrativa”.
- `pacientes/test_acompanhamento.py:29-38`: o teste confirma que o profissional passa a ver o prontuário e exportar o registro após se vincular.
- Teste exploratório confirmou vínculo a paciente arquivado e leitura do histórico.

**Impacto:** acesso horizontal indevido; qualquer profissional pode obter o histórico completo de qualquer paciente, inclusive arquivado. Contraria o requisito de autorização administrativa.

**Recomendação:** criar `SolicitacaoVinculo` com status pendente/aprovado/recusado; aprovação por admin; bloquear pacientes arquivados; notificar admin; registrar auditoria; permitir revogação; testes de 403/404 e aprovação.

---

#### A-02 — Sem troca ou recuperação de senha

**Evidências:**
- `usuarios/urls.py:4-10`: apenas login, logout, lista, criação, edição e perfil.
- `usuarios/forms.py:54-55`: `password = None` no formulário de edição.
- `usuarios/views.py:88-91`: perfil somente leitura.
- Não há configuração de e-mail em `core/settings.py`.

**Impacto:** o admin define e conhece a senha de todos; o usuário não pode trocá-la nem recuperá-la; uma senha comprometida permanece válida indefinidamente.

**Recomendação:** usar `PasswordChangeView` e `PasswordResetView` do Django; configurar SMTP; token com expiração; forçar troca no primeiro acesso; notificar alterações; auditar; testar enumeração de usuário e expiração.

---

#### A-03 — Sem proteção contra força bruta, MFA ou timeout de sessão

**Evidências:**
- `usuarios/views.py:12-32`: login direto com `AuthenticationForm`, sem limite de tentativas.
- `core/settings.py`: não há `SESSION_COOKIE_AGE`, `SESSION_EXPIRE_AT_BROWSER_CLOSE`, django-axes ou equivalente.
- Sessão padrão do Django: 2 semanas.

**Impacto:** credential stuffing/força bruta; sessão aberta em computador compartilhado da ONG; takeover de conta administrativa.

**Recomendação:** rate limit/lockout progressivo; CAPTCHA após falhas; MFA para admin; timeout de 15–30 minutos; `SESSION_EXPIRE_AT_BROWSER_CLOSE=True`; cookie seguro; “sair de todos os dispositivos”; alertas de login.

---

#### A-04 — Sem auditoria de acessos, exportações e vínculos

**Evidências:**
- Não há modelo de log de acesso/exportação.
- `prontuarios/views_relatorios.py` não registra quem exportou, quando ou com quais filtros.
- `pacientes/views.py:84-92` não registra vínculo/desvínculo.
- Banco local: 0 registros no admin log.

**Impacto:** impossível investigar vazamento, provar conformidade ou identificar uso indevido. O log do Django admin cobre apenas ações feitas no admin, não o fluxo da aplicação.

**Recomendação:** eventos auditáveis para login/logout, falhas de login, acesso a prontuário, exportação, vínculo/desvínculo, criação/edição/arquivamento; retenção; alertas; correlação por usuário/IP.

---

#### A-05 — Admin pode criar/editar prontuários e assumir autoria

**Evidências:**
- `prontuarios/views.py:17-36`: `criar_prontuario()` permite admin (via `acesso_clinico`) e grava `profissional=request.user`.
- `prontuarios/forms.py:8-15`: o formulário não escolhe profissional.
- `Prontuario.profissional` não tem `limit_choices_to` para perfil profissional.
- `prontuarios/tests.py:85-90`: teste permite admin editar.

**Impacto:** um usuário administrativo pode criar um registro clínico assinado como se fosse profissional, ou corrigir registros sem rastro. Isso compromete a autoria clínica.

**Recomendação:** restringir criação a profissionais; se admin precisar corrigir, usar fluxo de ajuste auditado com motivo e profissional responsável; exigir seleção de profissional quando aplicável; testar.

---

#### A-06 — Gestão de usuários sem proteção do último admin

**Evidências:**
- `usuarios/views.py:72-85`: admin pode editar qualquer usuário.
- `usuarios/forms.py:68-71`: permite alterar `perfil` e `ativo`, inclusive de si mesmo e de superusuários.
- `usuarios/models.py:60-64`: `is_admin()` e `is_master()` dependem de perfil/superuser.

**Impacto:** um admin pode desativar o último administrador ou se autodemover, deixando o sistema sem gestão. Pode também desativar um superusuário, bloqueando o Django admin.

**Recomendação:** impedir desativação/autodemissão do último admin; exigir confirmação; permitir recuperação via CLI documentada; auditar; testar cenários de lockout.

---

#### A-07 — Relatório exporta todos os pacientes vinculados sem seleção

**Evidências:**
- `prontuarios/views_relatorios.py:17`: campo `paciente` é `required=False`, com empty label “Todos os pacientes autorizados”.
- `prontuarios/views_relatorios.py:61-64`: se o campo estiver vazio, exporta todos.
- `prontuarios/test_integracao.py:44-50`: o teste confirma exportação de todos os vinculados para o profissional.

**Impacto:** um único clique gera um arquivo com todo o histórico de vários pacientes, incluindo registros de outros profissionais. Aumenta o impacto de vazamento e dificulta a minimização de dados.

**Recomendação:** exigir seleção de paciente por padrão; permitir “todos” apenas com confirmação explícita, permissão específica e auditoria; limitar período/volume; marca d'água com usuário e data; testar.

---

#### A-08 — Ausência de controles operacionais de LGPD

**Evidências:**
- Não há modelo/página de consentimento, aviso de privacidade, retenção ou atendimento a titulares.
- Dados clínicos de crianças/adolescentes; fotos; backups; exportações; CDN/ViaCEP.
- `APRESENTACAO.md:54`: “validação operacional pendente”.

**Impacto:** tratamento de dados sensíveis sem base legal documentada, sem transparência e sem processo de resposta a titulares. Risco jurídico, reputacional e de confiança.

**Recomendação:** mapear dados e bases legais; aviso de privacidade; consentimento do responsável quando aplicável; política de retenção; processo de acesso/correção/exclusão; criptografia; DPAs com fornecedores; plano de incidentes; encarregado/DPO; revisão jurídica.

---

#### A-09 — Dependência de CDN, Google Fonts e ViaCEP

**Evidências:**
- `templates/base.html:7-9`: Bootstrap, Bootstrap Icons e Google Fonts via CDN.
- `templates/base.html:162`: Bootstrap JS via CDN.
- `static/js/main.js:46`: consulta `https://viacep.com.br/ws/${cep}/json/`.

**Impacto:** em rede local/offline, a interface perde estilo e funcionalidades; há vazamento de IP/referrer para terceiros; a consulta de CEP envia dados para fora; ausência de SRI aumenta risco de supply chain.

**Recomendação:** vendorizar Bootstrap, ícones e fontes; usar SRI quando externo; tornar ViaCEP opcional e informar o usuário; preferir preenchimento manual ou proxy com consentimento; testar offline.

---

#### A-10 — Implantação não preparada para produção

**Evidências:**
- `requirements.txt:1-7` não inclui Gunicorn/Waitress, WhiteNoise, dj-database-url, Sentry etc.
- `core/settings.py:60-83`: SQLite por padrão.
- `core/urls.py:11`: mídia via `static()`.
- Não há Dockerfile, Procfile, render.yaml, railway.json, fly.toml, CI ou README.
- `APRESENTACAO.md:71`: “Não declare produção concluída”.

**Impacto:** não há caminho reproduzível de deploy; em produção, estáticos/mídia podem não ser servidos, SQLite pode degradar com concorrência e não há HTTPS/monitoramento.

**Recomendação:** settings de produção; Gunicorn/Uvicorn + Nginx ou PaaS; PostgreSQL; WhiteNoise ou servidor de estáticos; storage de mídia; TLS; health check; logs; backups; pipeline; runbook.

---

### C.3 Médio

#### M-01 — Telefone e parentesco do paciente opcionais

**Evidências:** `pacientes/models.py:32` (`telefone` com `blank=True`), `:50` (`parentesco_responsavel` com `blank=True`); `pacientes/forms.py`; teste exploratório aceitou ambos vazios.

**Impacto:** contato incompleto, dificuldade de comunicação com responsáveis e de automação por WhatsApp. O telefone do responsável é obrigatório no model, mas pode ser contornado via ORM/admin.

**Recomendação:** tornar obrigatórios ou condicionais; validar no formulário e no banco; migração de limpeza; testar exceções.

---

#### M-02 — Busca sem acentos não funciona

**Evidências:** `pacientes/views.py:105-117` usa `nome__icontains`; `prontuarios/views.py:79-81` idem. Teste exploratório: `Jose` e `JOSÉ` não encontram “José da Silva” no SQLite.

**Impacto:** pacientes não localizados, duplicidade de cadastros, atendimento mais lento.

**Recomendação:** campo normalizado (sem acentos, minúsculo) mantido por `save()`/signal; ou PostgreSQL `unaccent`; backfill; testes com acentos e maiúsculas.

---

#### M-03 — Relatórios sem cabeçalho institucional

**Evidências:** `prontuarios/views_relatorios.py:80`, `:93`, `:107` geram apenas o título “Relatório de registros clínicos”; não há logo, CNPJ, endereço, data de geração, usuário, filtros ou numeração.

**Impacto:** documento com aparência não oficial; difícil rastrear origem e validade.

**Recomendação:** cabeçalho/rodapé com logo, dados da entidade, data/hora, usuário, filtros aplicados, numeração e aviso de confidencialidade; testar PDF/DOCX/ODT.

---

#### M-04 — Sem anexos em prontuários

**Evidências:** `prontuarios/models.py` não tem `FileField`; migrações não incluem anexos.

**Impacto:** exames, laudos e documentos ficam fora do sistema, sem vínculo, controle de acesso ou backup.

**Recomendação:** `AnexoProntuario` com storage protegido, limite de tamanho/tipo, antivírus, auditoria, exclusão lógica; testar upload/download.

---

#### M-05 — Sem logs estruturados ou monitoramento de erros

**Evidências:** `core/settings.py` não define `LOGGING`; não há Sentry/OpenTelemetry/health check.

**Impacto:** erros em produção passam despercebidos; investigação depende de acesso ao console.

**Recomendação:** logging estruturado, rotação, Sentry, uptime check, alertas; mascarar dados sensíveis.

---

#### M-06 — Dependências não fixadas, venv quebrado e ausência de CI

**Evidências:** `requirements.txt:1-7` usa `>=`; `.venv/pyvenv.cfg:1-3` aponta para Python de outro usuário; 2 testes falharam por falta de `reportlab`; não há CI.

**Impacto:** build não reproduzível; onboarding e deploy falham; regressões não detectadas.

**Recomendação:** fixar versões/lockfile; documentar Python 3.12; corrigir venv; CI com `check`, `makemigrations --check`, testes e `pip-audit`; README.

---

#### M-07 — `ativo` e `is_active` duplicados

**Evidências:** `usuarios/models.py:45`; `usuarios/middleware.py:10`; `usuarios/views.py:20`.

**Impacto:** duas fontes de verdade; desativação pode parecer inconsistente; logout inesperado.

**Recomendação:** unificar em `is_active` ou sincronizar via `save()`; migração; testes.

---

#### M-08 — Parsing frágil de `ALLOWED_HOSTS` e `DATABASE_URL`

**Evidências:** `core/settings.py:13` faz `split(',')` sem `strip()`; `:65-74` usa `urlparse` sem `unquote` para usuário/senha/nome.

**Impacto:** hosts com espaço não funcionam; senhas com caracteres especiais quebram a conexão.

**Recomendação:** usar `django-environ`/`dj-database-url` ou parser robusto; validar; testar.

---

#### M-09 — Admin bypassa validações de CPF/data e campos clínicos

**Evidências:** `pacientes/admin.py:5-10` usa ModelAdmin padrão; `PacienteForm.clean_cpf()` e `clean_data_nascimento()` não são aplicados no admin.

**Impacto:** CPF inválido, data futura ou campo clínico editado por staff sem as regras da aplicação.

**Recomendação:** usar ModelForm customizado no admin ou tornar campos sensíveis readonly; testar.

---

#### M-10 — Relatórios carregam tudo em memória e incluem arquivados sem decisão

**Evidências:** `prontuarios/views_relatorios.py:54-56` não filtra `paciente__ativo`; `:64` monta `linhas` com todos os registros; `:75` usa `BytesIO`.

**Impacto:** consumo de memória/tempo em bases maiores; relatórios podem incluir pacientes arquivados sem critério explícito.

**Recomendação:** filtro explícito de ativos/arquivados; streaming/iterator; limite de linhas; testes de carga.

---

### C.4 Baixo

#### B-01 — Duplicação de labels e lógica de aniversário

**Evidências:** `prontuarios/views_relatorios.py:35-43` e `:123-124` mantêm duas listas de labels; `pacientes/views.py:24-38` repete lógica de `Paciente.aniversario_esta_semana()`.

**Impacto:** divergência futura; manutenção desnecessária.

**Recomendação:** derivar labels de uma única fonte; usar método do model ou query única.

---

#### B-02 — Sem README/runbook operacional

**Evidências:** existe `APRESENTACAO.md`, mas não README; instruções apontam para `.venv` quebrado.

**Impacto:** dificuldade de instalar, operar, restaurar e transferir o projeto.

**Recomendação:** README com pré-requisitos, instalação, variáveis, migrações, testes, deploy, backup/restore e troubleshooting.

---

#### B-03 — `tmp/` e `scratch/` dentro do projeto

**Evidências:** `tmp/comparacao_colega`, `tmp/review-deps`, `tmp/pdfs`, `scratch/populate_db.py`.

**Impacto:** artefatos grandes, cópias de código e segredo de demonstração no mesmo diretório; risco de empacotar lixo ou dados sensíveis.

**Recomendação:** mover para fora do artefato de deploy; ignorar no `.gitignore`; limpar antes de publicar.

---

#### B-04 — `except` amplo e testes de usuários vazios

**Evidências:** `usuarios/views.py:62-67` captura `Exception` genérica; `usuarios/tests.py:1-3` é apenas stub.

**Impacto:** erros de banco mascarados; regressões em CRUD de usuários sem cobertura.

**Recomendação:** capturar `IntegrityError`, logar; adicionar testes de criação/edição/perfis/senha.

---

### C.5 Pontos positivos verificados

- **Autorização por objeto** centralizada em `pacientes_visiveis()`; profissionais sem vínculo recebem 404, não 403, evitando enumerar pacientes.
- **CSRF** habilitado; logout via POST; `next` do login validado contra open redirect.
- **Proteção de histórico**: `Prontuario.paciente` e `Prontuario.profissional` usam `PROTECT`; paciente é arquivado, não excluído; `PacienteAdmin` bloqueia delete.
- **Validações**: CPF com dígitos verificadores, CEP, data futura, data da próxima consulta.
- **Relatórios**: CSV com mitigação de fórmula; PDF com `escape`; `Cache-Control: private, no-store`.
- **Testes de permissão** cobrem recepção, profissional sem vínculo, equipe, revogação, desativação e arquivamento.
- **Separacão de apps** e migrações consistentes; usuário customizado desde o início.

---

## D. Matriz de requisitos

### D.1 Legenda dos itens de reunião

Para evitar duplicidade, os itens de reunião foram consolidados como **M01–M15**. A numeração M é desta análise, não da ata.

| Código | Item consolidado |
|---|---|
| M01 | Telefone do paciente e parentesco do responsável obrigatórios |
| M02 | Vínculo profissional–paciente com aprovação administrativa |
| M03 | Cabeçalho/logo institucional nos relatórios |
| M04 | Auditoria e versionamento de prontuários |
| M05 | Anexos em prontuários |
| M06 | Busca insensível a acentos |
| M07 | Troca e recuperação de senha |
| M08 | Restrição por rede local e horário de atendimento |
| M09 | WhatsApp para aniversariantes |
| M10 | Google Forms para pré-cadastro |
| M11 | Gestão de parceiros |
| M12 | Módulo financeiro |
| M13 | Hospedagem |
| M14 | Backup automático |
| M15 | LGPD, consentimento e privacidade |

**Origem:** RF01–RF11 e RNF01–RNF10 documentados em `tmp/pdfs/requisitos_7.png` e `requisitos_8.png`; itens de reunião consolidados como M01–M15. **M02 = item 6 de Lucas / item 5 de Murylo.**

### D.2 Matriz consolidada

| ID | Requisito | Origem | Situação atual | Evidências | Problema identificado | Risco/impacto | Recomendação técnica | Dependências | Esforço estimado | Testes necessários |
|---|---|---|---|---|---|---|---|---|---|---|
| R01 | Cadastro de usuários com perfis | RF01 | Implementado | `usuarios/models.py:5-45`; `usuarios/forms.py:17-51`; `usuarios/views.py:42-85`; `usuarios/admin.py:6-16` | Perfis hardcoded; master=admin; sem permissões granulares; admin de app pode editar superusuário | Médio; manutenção e escalabilidade | Migrar para grupos/permissões ou documentar; proteger último admin | Definição de papéis | 2–4 dias | CRUD, troca de perfil, último admin |
| R02 | Autenticação + ciclo de senha | RF02 + M07 | Parcialmente implementado | `usuarios/views.py:12-39`; `usuarios/urls.py:4-10`; `usuarios/forms.py:54-55`; `settings.py:85-90` | Login/logout OK; sem troca/reset/força de troca; sem e-mail | Alto; credenciais compartilhadas e sem rotação | `PasswordChangeView`/`PasswordResetView`, SMTP, token, primeiro acesso | SMTP e política de senha | 3–5 dias | Change/reset, expiração, enumeração |
| R03 | Cadastro de pacientes + telefone/parentesco | RF03 + M01 | Parcialmente implementado | `pacientes/models.py:21-52`; `pacientes/forms.py:16-45`; teste exploratório | `telefone` e `parentesco_responsavel` aceitam vazio | Médio; contato incompleto e WhatsApp inviável | Tornar obrigatórios/condicionais; validar no form e no banco | Decisão de negócio; dados existentes | 1–2 dias | Form inválido, migração, exceções |
| R04 | Cadastro de profissionais | RF04 | Implementado | `usuarios/models.py:13-43`; `usuarios/forms.py:29-40`; `usuarios/views.py:54-69` | Sem validação de registro por conselho; sem documento | Baixo/médio; dados incompletos | Validar formato/registro; anexar documento se necessário | Regras dos conselhos | 1–3 dias | Criação/edição, campos obrigatórios |
| R05 | Prontuário eletrônico + anexos | RF05 + M05 | Implementado com problemas | `prontuarios/models.py:6-59`; `prontuarios/forms.py:8-65`; `prontuarios/views.py:17-64`; sem `FileField` | Conteúdo clínico OK; sem anexos, versão ou auditoria | Alto; integridade e documentação | Anexos protegidos; auditoria/versão; restringir autoria | Storage, antivírus, retenção | 1–2 semanas | Upload, acesso, versões, autoria |
| R06 | Evolução periódica | RF06 | Parcialmente implementado | `prontuarios/models.py:41-47`; `prontuarios/forms.py:25-27`; `APRESENTACAO.md:42` | Campos existem; sem escalas/indicadores estruturados | Médio; dados pouco comparáveis | Definir indicadores com a entidade; campos estruturados | Validação clínica | 1–2 semanas | Formulário, relatórios, consistência |
| R07 | Compartilhamento autorizado + aprovação | RF07 + M02 | Implementado com problemas | `pacientes/views.py:84-92`; `pacientes/models.py:42-46`; `APRESENTACAO.md:17,29,91`; `test_acompanhamento.py:29-38` | Auto-vínculo sem aprovação; aceita arquivado; vê histórico completo | Crítico/alto; acesso horizontal indevido | Solicitação + aprovação admin; bloquear arquivado; auditar; revogar | Modelo/telas/notificações | 3–5 dias | 403/404, aprovação, arquivado, revogação |
| R08 | Atualização cadastral | RF08 | Implementado com problemas | `pacientes/views.py:145-180`; `usuarios/views.py:72-85`; `pacientes/forms.py:47-59` | Funciona; sem histórico de alterações; admin edita tudo | Médio; alterações silenciosas | Auditar alterações; versionar campos sensíveis | Auditoria | 2–3 dias | Permissões, diff, audit |
| R09 | Pesquisa de pacientes + acentos | RF09 + M06 | Parcialmente implementado | `pacientes/views.py:95-117`; `prontuarios/views.py:79-81`; teste exploratório | `icontains` no SQLite não ignora acentos; `Jose` não acha `José` | Médio; duplicidade e dificuldade de atendimento | Campo normalizado ou `unaccent` no Postgres; backfill | Banco/migração | 2–3 dias | Acentos, maiúsculas, CPF, data |
| R10 | Relatórios + cabeçalho institucional | RF10 + M03 | Implementado com problemas | `views_relatorios.py:51-119`; `templates/prontuarios/relatorios.html`; `test_integracao.py:40-43` | Formatos OK; recepção exporta clínico; sem logo/cabeçalho; exporta todos os vinculados | Crítico; LGPD e documento não oficial | Remover recepção; exigir paciente; cabeçalho/rodapé; auditoria | Decisão de quem exporta; identidade visual | 3–5 dias | 403 recepção, filtros, header, CSV injection |
| R11 | Histórico + auditoria/versionamento | RF11 + M04 | Parcialmente implementado | `prontuarios/models.py:49-56`; `prontuarios/views.py:67-89`; 0 admin log | Histórico ordenado/preservado; sem versões/diff | Alto; integridade e accountability | Modelo de versões + audit log; soft delete; retenção | Política de retenção | 1–2 semanas | Edição, versão, diff, delete bloqueado |
| R12 | Controle de acesso + rede/horário | RNF01 + M08 | Parcialmente implementado | `pacientes/permissoes.py`; `prontuarios/tests.py`; sem middleware de rede/horário | Regras por perfil/paciente OK; sem MFA/rate limit/timeout/rede | Alto; acesso indevido | Hardening de auth + middleware opcional de rede/horário | Política e infra | 3–5 dias + 1–2 dias | Matriz de permissões, IP/CIDR, horário, proxy |
| R13 | Privacidade/sigilo + LGPD | RNF02 + M15 | Implementado com problemas | `permissoes.py:25-27`; `views_relatorios.py:51-64`; `core/urls.py:11`; sem consentimento/retenção | Recepção exporta; mídia pública; sem consentimento/retenção/DSR | Crítico; LGPD/ANPD | Corrigir vazamentos; política de privacidade; consentimento; retenção; DSR; criptografia | Jurídico, DPO, infra | 2–4 semanas | Acesso, export, mídia, retenção, DSR |
| R14 | Usabilidade | RNF03 | Parcialmente implementado | Templates; `APRESENTACAO.md:55`; CDN | UI consistente; sem teste com usuários; depende de internet | Médio; adoção | Teste de usabilidade, WCAG, assets offline | ONG/design | 1–2 semanas | Questionário, teclado, leitor de tela, offline |
| R15 | Desempenho | RNF04 | Não foi possível verificar | Sem load tests; `views_relatorios.py` em memória; SQLite | Sem benchmark; relatórios carregam tudo | Médio; degradação | Load test, query counts, streaming, índices | Ambiente de teste | 3–5 dias | 100 usuários, 10k registros, p95 |
| R16 | Integridade/confiabilidade | RNF05 | Parcialmente implementado | `PROTECT`; arquivamento; `prontuarios/tests.py`; admin delete | Boas proteções; sem versão/auditoria; admin pode excluir prontuário | Alto; perda/alteração | Soft delete, audit, constraints, backup | Auditoria/backup | 1–2 semanas | Delete, restore, constraints, concorrência |
| R17 | Manutenibilidade | RNF06 | Parcialmente implementado | Apps separadas, migrações, testes; `requirements.txt:1-7`; `.venv/pyvenv.cfg:1-3`; sem README/CI | Reproducibilidade baixa | Médio; regressões e deploy | Pin/lock, CI, README, runbook, corrigir venv | DevOps | 3–5 dias | CI matrix, fresh install |
| R18 | Compatibilidade | RNF07 | Não foi possível verificar | CDN/fonts/ViaCEP; sem matriz de navegadores | Depende de internet; não testado | Médio; falha offline | Vendorizar assets; testar Chrome/Firefox/Edge | Infra | 2–3 dias | Offline, browsers, mobile |
| R19 | Backup automático | RNF08 + M14 | Não implementado | `backups/` manual; `APRESENTACAO.md:60`; sem agenda | Sem automação/criptografia/offsite/restore | Crítico; perda/vazamento | Backup automático criptografado, offsite, retenção, restore drills | Infra/storage | 2–5 dias | Restore, checksum, RPO/RTO |
| R20 | Disponibilidade/hospedagem | RNF09 + M13 | Não implementado | Sem WSGI/static/media/HTTPS; SQLite; sem monitoring | Não há deployment de produção | Crítico; indisponibilidade/insegurança | Settings de produção, servidor, DB, TLS, monitoramento | Decisão de hosting/orçamento | 1–2 semanas | Smoke, failover, TLS, uptime |
| R21 | Crescimento | RNF10 | Não foi possível verificar | Sem load tests; SQLite; relatórios em memória | Capacidade não medida | Médio | Load tests, Postgres, índices, async | R15/R20 | 1 semana | 10x dados, concorrência |
| R22 | WhatsApp aniversariantes | M09 | Não implementado | `pacientes/views.py:24-38` só lista; sem API/token/template | Não envia; sem opt-in | Baixo/médio; engajamento e LGPD | MVP manual `wa.me`; depois Cloud API com opt-in/template | Decisão/Meta/consentimento | 1–2 dias / 1–2 semanas | Opt-out, idempotência, template, falha |
| R23 | Google Forms | M10 | Não implementado | Sem integração; cadastro só interno | Sem pré-cadastro público | Baixo/médio; duplicidade/terceiros | Usar só para pré-cadastro administrativo com consentimento e revisão | Decisão/Google Cloud/LGPD | 3–5 dias / 1–2 semanas | Submissão, duplicidade, validação |
| R24 | Gestão de parceiros | M11 | Não implementado | Sem model/CRUD; `models.py` só pacientes/usuários | Sem cadastro/gestão | Baixo/médio; perda de gestão | `Parceiro` + CRUD admin + relatórios; definir escopo | Definição de parceiro | 1–2 semanas | CRUD, permissões, relatórios |
| R25 | Módulo financeiro | M12 | Não implementado | Sem model/gateway | Sem controle financeiro | Médio; gestão manual | MVP manual (mensalidades/doações/despesas) + export; gateway depois | Escopo contábil/gateway | 2–4 semanas / 6–10 semanas | Cálculos, status, recibos, conciliação |

---

## E. Requisitos não implementados ou incompletos

### E.1 Prioridade crítica

1. **R13 / C-01 — Sigilo clínico da recepção**: a recepção exporta dados clínicos. Corrigir antes de qualquer uso real.
2. **R07 / A-01 — Aprovação de vínculo**: o auto-vínculo precisa ser substituído por solicitação + aprovação admin; pacientes arquivados devem ser bloqueados.
3. **R11 / C-04 — Auditoria e versionamento**: sem isso, não há como provar autoria, integridade ou conformidade.
4. **R19 / C-05 — Backup**: cópias manuais no projeto não são backup confiável.
5. **R20 / A-10 — Hospedagem**: não há configuração de produção; o sistema não deve ser exposto como está.

### E.2 Prioridade alta

6. **R02 / A-02 / A-03 — Ciclo de senha e proteção de login**: troca, reset, bloqueio por tentativas, MFA e timeout.
7. **R13 / A-08 — LGPD**: consentimento, aviso, retenção, DSR, criptografia e DPAs.
8. **A-04 — Auditoria de acessos/exportações**: distinta do versionamento clínico; precisa registrar quem viu/exportou.
9. **A-05 — Autoria clínica**: admin não deve assinar prontuário como profissional.
10. **A-06 — Último admin**: evitar lockout administrativo.
11. **A-07 — Exportação em massa**: exigir paciente ou confirmação explícita.
12. **A-09 — Dependências externas**: vendorizar assets e tornar CEP opcional.

### E.3 Prioridade média

13. **R03 / M-01 — Telefone e parentesco**: obrigatórios ou condicionais.
14. **R09 / M-02 — Busca sem acentos**: campo normalizado ou `unaccent`.
15. **R10 / M-03 — Cabeçalho institucional**: logo, entidade, data, filtros, página.
16. **R05 / M-04 — Anexos**: storage protegido e auditoria.
17. **R12 / M-08 — Rede/horário**: middleware opcional, com bypass e auditoria.
18. **R17 / M-06 — Reproducibilidade**: lockfile, CI, README, venv corrigido.
19. **R14 / R18 — Usabilidade/compatibilidade**: teste com a ONG e offline.

### E.4 Novas funcionalidades (não implementadas)

20. **R22 — WhatsApp aniversários**: só exibição no dashboard.
21. **R23 — Google Forms**: nenhuma integração.
22. **R24 — Parceiros**: nenhum modelo ou tela.
23. **R25 — Financeiro**: nenhum modelo ou tela.

---

## F. Melhorias de segurança

### F.1 Segredos e configuração

- Remover `.env` do artefato, do histórico e de qualquer pasta compartilhada; criar `.gitignore`.
- Rotacionar `SECRET_KEY` e todas as senhas de demonstração.
- Separar settings `base/dev/prod`; `DEBUG=False` em produção.
- Usar secret manager (variáveis do provedor, Vault, SSM) em vez de arquivo local.
- Validar `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` e `SECURE_PROXY_SSL_HEADER`.
- Remover `scratch/populate_db.py` do deploy; se precisar de seed, usar comando separado e dados sintéticos.

### F.2 Autenticação e sessão

- `PasswordChangeView` + `PasswordResetView` com e-mail e token expirável.
- Forçar troca no primeiro acesso e após reset administrativo.
- Rate limit/lockout progressivo; CAPTCHA após falhas; alerta de login suspeito.
- MFA para `master`, `admin` e superusuários.
- `SESSION_COOKIE_AGE` de 15–30 minutos; `SESSION_EXPIRE_AT_BROWSER_CLOSE=True`.
- `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SESSION_COOKIE_HTTPONLY=True`.
- Botão “sair de todos os dispositivos” e rotação de sessão após troca de senha.

### F.3 Autorização

- Substituir auto-vínculo por solicitação com aprovação admin.
- Bloquear vínculo a paciente arquivado.
- Exigir paciente em relatórios ou confirmação explícita para “todos”.
- Restringir criação de prontuário a profissionais; admin só corrige com auditoria.
- Impedir desativação/autodemissão do último admin.
- Revisar se recepção realmente precisa ver CPF, RG, endereço e foto; aplicar minimização.

### F.4 Proteção de dados

- Mídia privada com view autenticada e verificação de vínculo.
- Criptografia em repouso (DB, backups, storage) e TLS em trânsito.
- Validar upload: tamanho, MIME real, dimensões, EXIF, antivírus.
- Mascarar dados sensíveis em logs e mensagens de erro.
- Política de retenção e descarte; não manter backups indefinidamente.
- Evitar CDN/Google Fonts/ViaCEP em contexto clínico; se inevitável, informar e obter consentimento.

### F.5 Auditoria e integridade

- Audit log append-only para login, logout, falha de login, acesso a prontuário, exportação, vínculo, edição e exclusão.
- Versionamento de prontuário com diff, autor, data/hora, IP e motivo.
- Soft delete; bloquear exclusão física no admin.
- Rotina de verificação de integridade e alerta de alterações fora do fluxo.

### F.6 Infraestrutura

- Servidor WSGI (Gunicorn/Uvicorn) atrás de Nginx ou PaaS.
- PostgreSQL gerenciado; migrar de SQLite antes de uso concorrente.
- `collectstatic` + WhiteNoise/Nginx; storage de mídia privado.
- HTTPS obrigatório, HSTS, redirect, cookies seguros.
- Firewall, fail2ban, atualizações, backup, monitoramento e alertas.
- Ambiente de staging separado; nunca testar em produção.

### F.7 LGPD e governança

- Mapeamento de dados e bases legais; aviso de privacidade.
- Consentimento do responsável para foto, WhatsApp e compartilhamento.
- Processo de acesso/correção/exclusão de titulares.
- DPAs com hospedagem, backup, WhatsApp/Google, quando aplicável.
- Plano de resposta a incidentes e comunicação à ANPD/titulares.
- Encarregado/DPO e treinamento da equipe.

---

## G. Novas funcionalidades: viabilidade e recomendações

### G.1 WhatsApp para aniversariantes

**Situação atual:** o dashboard lista aniversariantes da semana (`pacientes/views.py:24-38`), mas não há envio, opt-in, template ou integração.

**Opções:**

| Opção | Como funciona | Custo | Prós | Contras |
|---|---|---|---|---|
| Manual assistido | Tela gera link `wa.me` com mensagem pré-preenchida; staff envia | Zero de API | Rápido, sem aprovação Meta, controle humano | Manual, não escala, depende do celular |
| Cloud API oficial | Meta Business + número + template aprovado + envio via API | Por mensagem; sem mensalidade obrigatória | Automatizável, rastreável | Aprovação, opt-in, categoria, LGPD, webhook |
| Automação não oficial | Bibliotecas de WhatsApp Web | Baixo | “Funciona” rápido | Viola ToS, risco de banimento, inseguro; não recomendado |

**Custo oficial (referência):** a Meta cobra por mensagem entregue, com categorias marketing/utilidade/autenticação/serviço. Para o Brasil, a tabela de referência de out/2026 indica **marketing ~R$ 0,49**, **utilidade ~R$ 0,05** e **serviço ~R$ 0,035** por mensagem, com **1.000 mensagens de serviço gratuitas por mês** por número. Uma mensagem de aniversário tende a ser classificada como **marketing**; confirme a categoria no painel da Meta. Para 13 pacientes, o custo mensal é trivial; o custo real é aprovação, consentimento e operação.

**Recomendação:** começar com **manual assistido** e cadastro de opt-in; evoluir para Cloud API somente se houver volume e consentimento. Usar o **telefone do responsável**, não o telefone do paciente (que é opcional). Não incluir dados clínicos na mensagem. Registrar envio, falha e opt-out; idempotência por paciente/ano.

**Esforço:** 1–2 dias (manual); 1–2 semanas (API + template + webhook).  
**Decisões pendentes:** opt-in, categoria, quem envia, orçamento, fornecedor.

---

### G.2 Google Forms para pré-cadastro

**Situação atual:** cadastro apenas interno; nenhuma integração com Google Forms.

**Viabilidade técnica:** a Google Forms API permite criar/ler formulários e respostas, mas **não permite submeter respostas**; formulários criados via API após 30/06/2026 nascem **não publicados** e precisam ser publicados explicitamente. O uso padrão é **sem custo adicional**, sujeito a quotas (ex.: 975 leituras/minuto/projeto; 450 leituras caras/minuto/projeto; 375 escritas/minuto/projeto). Excedentes podem gerar cobrança no futuro.

**Recomendação:** usar Google Forms apenas como **pré-cadastro administrativo** (nome, nascimento, responsável, telefone, consentimento), com revisão manual e deduplicação por CPF/nome+nascimento. Não coletar dados clínicos no Google Forms. Alternativa mais controlada: formulário público nativo no Django, com CAPTCHA/rate limit, mantendo os dados no próprio sistema.

**Riscos:** duplicidade, spam, dados em terceiro (Google Drive), consentimento, residência de dados, indisponibilidade do Google.  
**Esforço:** 3–5 dias (formulário manual + importação); 1–2 semanas (API + webhook + deduplicação).  
**Decisões pendentes:** usar ou não; campos; quem revisa; retenção; DPA.

---

### G.3 Restrição por rede local e horário de atendimento

**Situação atual:** não existe middleware ou configuração de rede/horário.

**Viabilidade:** alta, mas é mais **política** do que técnica. Se o sistema for local, a rede já limita o acesso; se for nuvem, uma allowlist de IP é frágil (IP dinâmico, NAT, celular). A restrição por horário pode ser feita com middleware usando `America/Sao_Paulo`, dias úteis, feriados e bypass de admin.

**Cuidados:** atrás de proxy, só confiar em `X-Forwarded-For` se o proxy for controlado; IPv4/IPv6; não bloquear backups/migrações; prever emergências; registrar tentativas bloqueadas; não usar isso como substituto de autenticação/MFA.

**Recomendação:** implementar como política opcional, desativada por padrão, com `ALLOWED_NETWORKS`, `ACCESS_HOURS`, bypass de admin e auditoria. Só ativar depois de decisão formal e teste com a equipe.

**Esforço:** 1–3 dias.  
**Decisões pendentes:** on-premise vs nuvem; faixas de IP; horários; exceções; VPN.

---

### G.4 Gestão de parceiros

**Situação atual:** não há modelo, CRUD ou relatório.

**Escopo sugerido:** `Parceiro` (nome, tipo, CNPJ, contato, telefone, e-mail, endereço, status, vigência, observações), `DocumentoParceiro`, `InteracaoParceiro` e relatórios de parceiros ativos/vencendo. Se houver encaminhamento de pacientes, criar vínculo com `Paciente` somente com consentimento e finalidade definida.

**Viabilidade:** alta para um registro administrativo; média para portal do parceiro com login e permissões próprias.  
**Riscos:** escopo ambíguo, dados de contato, contratos, LGPD, mistura com financeiro.  
**Recomendação:** discovery com a ONG para definir “parceiro” (doador, clínica, escola, fornecedor). Começar com CRUD admin-only + relatórios; portal depois.  
**Esforço:** 1–2 semanas (MVP); 2–4 semanas (documentos/contratos); 4–8 semanas (portal).

---

### G.5 Módulo financeiro

**Situação atual:** não há modelo, tela ou integração.

**Escopo sugerido (MVP manual):** `Plano`/`Cobranca`, `Pagamento`, `Despesa`, `Doador`, status (pendente/pago/atrasado/cancelado), vencimento, forma de pagamento, recibo, relatórios e exportação. Perfil “financeiro” separado do clínico; auditoria; conciliação manual.

**Gateway:** Pix/boleto/cartão exige contrato, taxas, webhooks, conciliação e PCI. Só faz sentido depois de medir volume e definir quem opera.

**Viabilidade:** alta para controle manual; média/alta para gateway.  
**Riscos:** escopo contábil, recibos, impostos, dados de doadores, acesso indevido, mistura com prontuário.  
**Recomendação:** começar manual, com exportação para contabilidade; gateway em fase posterior.  
**Esforço:** 2–4 semanas (manual); 6–10 semanas (gateway).  
**Decisões pendentes:** mensalidades vs doações; gateway; perfil de acesso; integração contábil.

---

### G.6 Hospedagem

**Situação atual:** não há configuração de produção. O sistema depende de `runserver`, SQLite, mídia local e `DEBUG`.

**Opções e preços verificados em 23/10/2026:**

| Opção | Preço verificado | Total estimado | Prós | Contras | Recomendação |
|---|---|---|---|---|---|
| PythonAnywhere Developer | US$ 10/mês | ~US$ 10–16/mês | Simples, WSGI, 1 app, 5 GB, 3 workers | MySQL em vez de Postgres; menos flexível; backup/limites a confirmar | Boa para MVP de baixo tráfego |
| DigitalOcean Droplet | a partir de US$ 4/mês | ~US$ 10–20/mês com backup/storage | Controle total, região São Paulo, Preço previsível | Exige Nginx/Gunicorn/Postgres/patch/backup | Boa se houver alguém de infra |
| DigitalOcean App Platform | a partir de US$ 5/mês (container) | ~US$ 15–25/mês com DB | Gerenciado, deploy simples | DB e storage cobrados à parte | Boa para equipe pequena |
| Render | web US$ 7/mês; Postgres US$ 6/mês; workspace Hobby US$ 0 | ~US$ 13–20/mês | Deploy Git, TLS, PITR, logs | Free spin-down; região/DPA a verificar | Boa opção PaaS |
| Railway | Hobby US$ 5/mês com US$ 5 de uso; memória US$ 10/GB/mês; CPU US$ 20/vCPU/mês | ~US$ 10–25/mês, variável | Rápido, usage-based | Conta pode variar; menos previsível | Bom para protótipo, não para orçamento fixo |
| On-premise | Hardware ~R$ 2.000–4.000 (estimativa) + UPS | Custo inicial + manutenção | Atende rede local; controle dos dados | Energia, hardware, backup, acesso remoto, segurança física | Se a rede local for requisito obrigatório |
| Shared hosting | ~R$ 10–50/mês (estimativa) | Variável | Barato | Suporte a Django/SSH/Postgres incerto | Não recomendar sem confirmação |

**Observações:**
- Preços em USD são listas oficiais dos provedores citados; conversão para BRL depende do câmbio e de impostos.
- “Total estimado” inclui domínio, backup e storage, mas **não é cotação**; taxas de cartão, egress e impostos podem alterar.
- Para dados de saúde, verificar **região no Brasil** e **DPA**; PythonAnywhere/Render/Railway podem exigir transferência internacional.
- O app precisa de ajustes para cada opção: `DATABASE_URL`, `ALLOWED_HOSTS`, estáticos, mídia, HTTPS, backup.

**Recomendação:** para baixo volume e equipe sem DevOps, **PythonAnywhere** ou **Render**; para controle e região Brasil, **DigitalOcean**; para rede local obrigatória, **on-premise** com backup offsite. Evitar shared hosting sem confirmação técnica.

---

### G.7 Backups

**Situação atual:** manuais, no diretório do projeto, sem criptografia/offsite/restore.

**Recomendação:**
- PostgreSQL: `pg_dump` diário + PITR se disponível; retenção 30 diários + 12 mensais.
- SQLite (transição): `sqlite3 .backup` ou `VACUUM INTO` consistente; migrar para Postgres o quanto antes.
- Mídia: backup separado de `media/`, criptografado.
- Destino: object storage com versioning/object lock, credenciais separadas, criptografia.
- Restore: teste mensal em ambiente isolado; validar contagens/checksums; documentar RPO/RTO.
- Segurança: MFA no provedor, acesso mínimo, logs, alerta de falha.
- LGPD: retenção definida, descarte seguro, não manter cópias eternas.

**Esforço:** 2–5 dias; custo de storage ~US$ 5/mês (estimativa).  
**Decisões pendentes:** RPO/RTO, retenção, provedor, responsável.

---

## H. Plano de ação priorizado

### Fase 0 — Contenção imediata (0–7 dias)

| Ação | Esforço | Critério de aceite |
|---|---|---|
| Corrigir C-01: remover recepção de relatórios clínicos | 0,5 dia | Teste 403 para recepção em todos os formatos |
| Rotacionar senhas/segredos; remover contas de demonstração do ambiente real | 1 dia | Nenhuma conta com senha compartilhada; `check --deploy` sem W009/W018 |
| Remover `.env`, `db.sqlite3` e `scratch/` do artefato; criar `.gitignore` | 0,5 dia | Pacote de deploy sem segredos/dados |
| Bloquear auto-vínculo a arquivados e exigir aprovação admin (versão mínima) | 1–2 dias | Profissional não consegue vincular sem aprovação; arquivado retorna 403 |
| Bloquear exclusão de prontuário no Django admin | 0,5 dia | `has_delete_permission=False`; teste |
| Copiar backup atual para local seguro/criptografado e testar restauração | 1 dia | Restauração validada em ambiente isolado |
| Ativar `DEBUG=False` e HTTPS no ambiente exposto | 1 dia | Redirect HTTPS, cookies Secure, HSTS |

### Fase 1 — Segurança e confiabilidade (2–4 semanas)

| Ação | Esforço | Critério de aceite |
|---|---|---|
| Auditoria/versionamento de prontuários | 1–2 semanas | Toda edição gera versão com autor, diff e motivo; delete bloqueado |
| Troca/reset de senha + política + primeiro acesso | 3–5 dias | Fluxos completos; token expira; testes |
| Rate limit/MFA/timeout de sessão | 3–5 dias | Bloqueio após N falhas; MFA admin; sessão expira |
| Auditoria de acessos/exportações/vínculos | 3–5 dias | Eventos consultáveis; exportação registrada |
| Mídia protegida + validação de upload | 2–3 dias | Foto só acessível a autorizado; limites aplicados |
| Relatório com cabeçalho/logo e exigência de paciente | 3–5 dias | PDF/DOCX/ODT com identidade; exportação mínima |
| Busca sem acentos | 2–3 dias | `Jose` encontra `José`; testes |
| Telefone/parentesco obrigatórios | 1–2 dias | Form inválido sem campos; migração |
| CI + lockfile + README + venv corrigido | 3–5 dias | Build limpo; 37 testes verdes |

### Fase 2 — Operação e LGPD (1–2 meses)

| Ação | Esforço | Critério de aceite |
|---|---|---|
| Hospedagem de produção com Postgres, TLS, estáticos/mídia | 1–2 semanas | Deploy reproduzível; smoke test; uptime |
| Backup automático criptografado/offsite + restore mensal | 2–5 dias | RPO/RTO documentados; restore testado |
| Política de privacidade, consentimento e retenção | 2–4 semanas (jurídico + técnico) | Documentos publicados; fluxos de DSR |
| Restrição por rede/horário (se decidido) | 1–3 dias | Middleware configurável; bypass admin; auditoria |
| Anexos em prontuários | 1–2 semanas | Upload/download protegidos; auditoria |
| Parceiros (MVP) | 1–2 semanas | CRUD admin + relatórios |
| Testes de carga e acessibilidade | 1–2 semanas | p95 aceitável; WCAG básico |

### Fase 3 — Expansão (2–4 meses)

| Ação | Esforço | Critério de aceite |
|---|---|---|
| Módulo financeiro manual | 2–4 semanas | Cobranças, pagamentos, despesas, recibos, relatórios |
| Gateway de pagamento (se decidido) | 6–10 semanas | Conciliação, webhooks, taxas, PCI |
| WhatsApp aniversários (manual → API) | 1–2 dias → 1–2 semanas | Opt-in, template, idempotência, logs |
| Google Forms (pré-cadastro) | 3–5 dias → 1–2 semanas | Deduplicação, consentimento, revisão |
| Dashboard de indicadores | 1–2 semanas | Métricas confiáveis e auditáveis |

---

## I. Estratégia de testes

### I.1 Testes unitários

- Permissões: matriz completa `master/admin/profissional/recepcionista` × rotas × métodos.
- `pacientes_visiveis()`: vínculo, revogação, arquivamento, usuário inativo.
- Formulários: CPF, CEP, data futura, telefone/parentesco, campos clínicos por perfil.
- Relatórios: filtros, formatos, CSV injection, cabeçalho, permissão.
- Busca: acentos, maiúsculas, CPF, data, paginação.
- Auditoria: toda ação crítica gera evento/versão.
- Backups: script, criptografia, retenção, checksum.

### I.2 Testes de integração

- Fluxo admin: cria usuário, paciente, vínculo, prontuário, relatório.
- Fluxo recepção: cadastro administrativo, sem clínico, 403 em relatórios clínicos.
- Fluxo profissional: solicita vínculo, admin aprova, vê histórico, cria registro, não edita de outro autor.
- Profissional sem vínculo: 404 em paciente/prontuário.
- Paciente arquivado: histórico visível, novo registro bloqueado, vínculo bloqueado.
- Reset de senha: token, expiração, uso único.
- Mídia: 403/404 sem permissão; 200 com permissão.
- Relatórios: PDF/DOCX/ODF com header e permissões.

### I.3 Testes de segurança

- `manage.py check --deploy` sem warnings críticos.
- `pip-audit`, `bandit`, `semgrep` no CI.
- OWASP ZAP baseline: XSS, CSRF, open redirect, IDOR.
- Força bruta: lockout, rate limit, CAPTCHA.
- Sessão: fixation, timeout, cookie flags, logout.
- Upload: arquivo grande, MIME falso, imagem com EXIF, path traversal.
- Autorização: tentar acessar IDs de outros pacientes/profissionais.
- CSV injection e PDF injection.
- Dependências: SRI, CDN, supply chain.

### I.4 Testes de desempenho

- 100 usuários simultâneos em leitura.
- 10.000 prontuários; relatório com 1.000/10.000 linhas.
- Query count nas listas e relatórios.
- Tempo de resposta p95; memória do PDF/DOCX.
- Concorrência SQLite vs PostgreSQL.

### I.5 Backup e restauração

- Restaurar backup em ambiente isolado.
- Comparar contagens e checksums.
- Simular falha no job e alerta.
- Medir RPO/RTO.
- Testar retenção e descarte.

### I.6 UAT e acessibilidade

- Roteiro com admin, recepção e 2 profissionais.
- Teste em Chrome, Firefox e Edge; notebook da ONG.
- Teste offline/rede local (CDN e ViaCEP).
- Teclado, leitor de tela, contraste, zoom 200%.
- Questionário de usabilidade e tempo de tarefa.

### I.7 CI

```yaml
# sugestão de pipeline
- ruff / flake8
- manage.py check
- manage.py makemigrations --check --dry-run
- manage.py test
- pip-audit
- bandit
- coverage >= 80% nos apps críticos
```

---

## J. Decisões pendentes

| ID | Decisão | Opções | Recomendação | Impacto | Prazo sugerido |
|---|---|---|---|---|---|
| J01 | WhatsApp: API oficial ou manual? | Manual `wa.me`; Cloud API; não fazer | Manual com opt-in; API depois | Custo/consentimento/operação | 30 dias |
| J02 | Google Forms: usar? | Forms; formulário nativo; não fazer | Pré-cadastro administrativo ou nativo | LGPD/duplicidade | 30 dias |
| J03 | Rede/horário: restringir? | Não; IP; horário; ambos | Política opcional com bypass | Disponibilidade/segurança | 45 dias |
| J04 | Parceiro: o que é? | Doador; clínica; escola; fornecedor | Discovery antes do modelo | Escopo | 30 dias |
| J05 | Financeiro: escopo? | Mensalidades; doações; despesas; gateway | MVP manual + exportação | Custo/complexidade | 60 dias |
| J06 | Hospedagem: onde? | PythonAnywhere; Render; DigitalOcean; on-prem | PaaS ou VPS com região Brasil | Custo/LGPD/operação | 30 dias |
| J07 | Backup: RPO/RTO? | 24h/4h; 1h/1h; outro | 24h/4h para começar | Continuidade | 30 dias |
| J08 | Auditoria: retenção? | 1 ano; 5 anos; indefinido | Definir com jurídico | LGPD/custos | 45 dias |
| J09 | Telefone/parentesco: obrigatórios? | Sim; condicional; não | Obrigatórios com exceções documentadas | Qualidade/contato | 30 dias |
| J10 | Relatório: por paciente ou todos? | Por paciente; todos com confirmação | Por paciente por padrão | Privacidade | 15 dias |
| J11 | Admin: master vs admin? | Unificar; separar; MFA obrigatório | Separar e exigir MFA | Governança | 45 dias |
| J12 | LGPD: base legal/DPO? | Consentimento; legítimo interesse; outro | Assessoria jurídica | Conformidade | 60 dias |
| J13 | Anexos: quais tipos? | PDF/imagem; qualquer; não | PDF/imagem com limite | Escopo/segurança | 60 dias |
| J14 | Django admin exposto? | Sim; restringir IP; desabilitar | Restringir + MFA | Segurança | 30 dias |

---

## K. Conclusão

O projeto demonstra domínio do fluxo clínico e uma base Django organizada. Para o objetivo acadêmico e para uma demonstração com dados fictícios, o sistema cumpre bem o papel. Para a Associação DownLoAd usar o sistema no dia a dia com dados reais de crianças e adolescentes, ainda há um caminho relevante de amadurecimento.

**O que já funciona bem:** cadastro de pacientes, perfis, prontuário, histórico, busca básica, relatórios em quatro formatos, arquivamento, regras de visibilidade e testes de permissão.

**O que impede a produção:** a recepção exporta dados clínicos; as credenciais de demonstração são compartilhadas; não há auditoria/versionamento; não há backup confiável; não há configuração de produção; e o auto-vínculo de profissionais elimina a aprovação administrativa exigida.

**Próximo passo recomendado:** executar a Fase 0 em uma semana, com foco em **conter exposição de dados e credenciais**. Em seguida, a Fase 1, com auditoria/versionamento, ciclo de senha, mídia protegida e CI. Somente depois disso discutir WhatsApp, Google Forms, parceiros e financeiro — essas funcionalidades são viáveis, mas não devem competir com os controles de segurança e privacidade.

**Veredito final:** **No-Go para produção**; **Go para demonstração controlada**. A prioridade não é adicionar telas, mas garantir que os dados sensíveis já existentes estejam protegidos, auditáveis e recuperáveis.

---

### Referências consultadas

- Documento de requisitos do projeto: `tmp/pdfs/requisitos_7.png` e `tmp/pdfs/requisitos_8.png`.
- Meta/WhatsApp Business Platform — preços e cobrança por mensagem: `https://developers.facebook.com/docs/whatsapp/pricing` (atualizado em 30/09/2026; consulta em 23/10/2026).
- Google Forms API — limites e overview: `https://developers.google.com/workspace/forms/api/limits` e `https://developers.google.com/workspace/forms/api/guides` (consulta em 23/10/2026).
- PythonAnywhere — preços: `https://www.pythonanywhere.com/pricing/` (consulta em 23/10/2026).
- DigitalOcean — preços: `https://www.digitalocean.com/pricing` (consulta em 23/10/2026).
- Render — preços: `https://render.com/pricing` (consulta em 23/10/2026).
- Railway — preços: `https://railway.com/pricing` (consulta em 23/10/2026).

**Observação final:** os valores de hospedagem e mensagens são referências de lista; não substituem cotação formal, contrato, DPA ou avaliação jurídica. Nenhum segredo do projeto foi reproduzido neste documento.