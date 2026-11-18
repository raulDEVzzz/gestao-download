# Plano — correções pendentes da revisão

> Estado em 17/11/2026. Nenhum código foi alterado nesta etapa.
> Os 10 lotes do `docs/revisao.md` já foram revisados. PA-02 foi corrigido no commit
> `e936cb8` (auditoria de parceiros + testes), portanto restam **15 achados**,
> não 16.

## 1. Ordem recomendada

| Onda | Itens | Critério | Esforço aprox. |
|---|---|---|---|
| 1 | P-08, U-06 | Privacidade de menores e continuidade do acesso administrativo | 1–1,5 dia |
| 2 | U-03, P-03, U-04 | Consistência de contas e qualidade dos dados de contato | 1–1,5 dia |
| 3 | P-04, R-06, P-05, P-06 | Datas, fuso e aniversários | 1–1,5 dia |
| 4 | R-05, R-04 | Integridade dos arquivos clínicos e desempenho do prontuário | 1,5–2 dias |
| 5 | F-03, PA-03, P-07, G-03 | Listas, busca e acessibilidade | 1–1,5 dia |

A ordem prioriza consequência real, não apenas a prioridade original do
`docs/revisao.md`: P-08 e U-06 têm impacto prático maior do que o rótulo “baixa”
sugere. Dentro de cada onda, a ordem listada é a ordem de execução.

Cada onda deve terminar com testes, `check`, `makemigrations --check --dry-run`
e Ruff. Nenhuma onda deve ser commitada sem `detect_changes` do GitNexus,
conforme o `AGENTS.md`.

### Leitura do grafo (GitNexus)

O índice estava em `77769ba` e foi atualizado para `a9f6202`
(2.396 nós, 4.578 arestas, 191 fluxos). Impacto upstream dos símbolos
principais:

| Símbolo | Risco | Diretos | Processos | Observação |
|---|---|---:|---:|---|
| `validar_ultimo_administrador` | LOW | 2 | 2 | Dois `clean()` de formulários |
| `validar_foto` | LOW | 2 | 0 | Dois formulários (ver correção abaixo) |
| `normalizar_telefone` | LOW | 4 | 0 | Paciente, parceiro e usuário |
| `_aniversariantes` | LOW | 2 | 6 | Dashboard e página de aniversários |
| `ProntuarioForm` | LOW | 1 | 0 | Formulário de prontuário |
| `_lista_pacientes` | LOW | 2 | 4 | Lista e “todos os pacientes” |
| `Usuario` | **HIGH** | 28 | 0 | Classe hub: 28 importadores diretos |
| `Paciente` | **HIGH** | 20 | 0 | Classe hub: 20 importadores diretos |
| `AnexoProntuario` | **HIGH** | 16 | 0 | 16 importadores diretos |

As views `editar_usuario`, `criar_usuario`, `upload_anexo`,
`detalhe_prontuario`, `detalhe_projeto` e `detalhe_parceiro` retornam
`UNKNOWN` no grafo porque o Django as despacha por URL, não por chamada
direta. Isso **não** significa que sejam seguras: todas foram confirmadas por
`urls.py`, templates e testes. O mesmo vale para `idade`,
`aniversario_hoje` e `aniversario_esta_semana`, chamados por atributo nos
templates.

**Correção que o grafo trouxe:** `validar_foto` tem dois chamadores —
`PacienteForm.clean_foto` e `PacienteAdminForm.clean_foto`
(`pacientes/admin.py`). O admin **não** reutiliza o `PacienteForm`; ele tem
um form próprio que só chama `validar_foto`. Portanto a sanitização de P-08
precisa ficar na função compartilhada de `pacientes/arquivos.py`, não apenas
no `clean_foto` do form da aplicação. O plano abaixo já reflete isso.

Os itens HIGH (`Usuario`, `Paciente`, `AnexoProntuario`) exigem suíte
completa e testes de admin, não apenas os testes da app alterada.

---

## Onda 1 — Privacidade e continuidade

### 1.1 P-08 — EXIF e dimensões de fotos de pacientes

**Arquivos:** `pacientes/arquivos.py`, `pacientes/forms.py`,
`pacientes/admin.py`, `pacientes/test_fotos.py`.

**Mudança proposta:**
- Manter a validação atual (extensão, 5 MB, Pillow `verify`).
- Acrescentar limite de dimensões (proposta: 4096 × 4096 px, em constante
  configurável) e redimensionar proporcionalmente acima disso, em vez de
  rejeitar, para não bloquear fotos comuns de celular.
- A sanitização deve ficar em `pacientes/arquivos.py`, na função
  compartilhada `validar_foto` (ou em uma função auxiliar chamada por ela):
  - aplicar `ImageOps.exif_transpose` para respeitar orientação;
  - remover EXIF/GPS e outros metadados;
  - converter para RGB (JPEG) ou manter RGBA (PNG/WEBP com transparência);
  - reencodar em memória e devolver um `UploadedFile` limpo.
- `validar_foto` passa a **retornar** o arquivo sanitizado, e não apenas
  validar. Os dois chamadores devem usar o retorno:
  - `PacienteForm.clean_foto` (`pacientes/forms.py`);
  - `PacienteAdminForm.clean_foto` (`pacientes/admin.py`), que tem form
    próprio e **não** reutiliza o `PacienteForm`.
- Se `validar_foto` continuar sem retorno, o admin salva a foto original com
  EXIF — por isso o retorno é parte obrigatória da correção, não detalhe.
- Fotos já existentes não são reprocessadas por esta mudança. Se o requisito
  de LGPD alcançar o acervo, criar depois um comando `sanitizar_fotos`
  (fora do escopo mínimo desta onda).

**Testes:**
- Imagem com EXIF/GPS: após o upload, `getexif()` do arquivo gravado está
  vazio e a orientação foi aplicada.
- Imagem 5000 × 1000: redimensionada proporcionalmente para o limite.
- Imagem 1000 × 5000: idem.
- PNG com transparência continua válido.
- Extensões proibidas, arquivo vazio, arquivo corrompido e > 5 MB continuam
  rejeitados.
- **Teste pelo admin:** upload via `PacienteAdminForm` grava a imagem
  sanitizada (sem EXIF), cobrindo o segundo chamador que o grafo revelou.

**Risco:** moderado. Reencodar altera bytes e pode mudar a qualidade da foto;
fixar `quality=90` para JPEG e testar visualmente. Não usar `verify()` e
`load()` no mesmo objeto sem reabrir o arquivo. `Paciente` é classe **HIGH**
no grafo (20 importadores): rodar a suíte completa, não só `pacientes`.

### 1.2 U-06 — Corrida no último administrador

**Arquivos:** `usuarios/regras.py`, `usuarios/views.py`, `usuarios/admin.py`,
`usuarios/test_ultimo_admin.py` (ou novo teste de concorrência).

**Mudança proposta:**
- Criar uma função autoritativa, por exemplo
  `validar_ultimo_administrador_com_bloqueio(...)`, que:
  - abre `transaction.atomic()`;
  - executa `administradores_ativos().select_for_update()` para travar as
    linhas relevantes;
  - só então valida e permite a alteração.
- Chamar essa função dentro da transação que salva a edição, tanto em
  `editar_usuario` quanto no `save_model` do admin.
- Manter a validação no `clean()` do formulário apenas para feedback rápido;
  ela não é a barreira de concorrência.
- Cobrir também `delete_model`/`delete_queryset` do admin com o mesmo
  bloqueio, já que excluir o último admin tem o mesmo efeito.

**Testes:**
- Dois formulários validados com o mesmo estado: o primeiro rebaixa o admin;
  o segundo, ao salvar, recebe `ValidationError` e não altera o banco.
- Rebaixar o único admin continua bloqueado.
- Rebaixar um admin quando existe outro ativo continua permitido.
- No SQLite o `select_for_update` é no-op; o teste de staleness sequencial
  ainda cobre a regra. Registrar que a garantia real de lock é do PostgreSQL.

**Risco:** médio. `select_for_update` exige transação e pode gerar deadlock se
a ordem de locks variar; travar sempre o mesmo conjunto (administradores
ativos) reduz isso. Não capturar a exceção e continuar.

---

## Onda 2 — Contas e contato

> **Atenção GitNexus:** `Usuario` é classe **HIGH** (28 importadores
> diretos). U-03 e U-04 mexem no modelo/views e podem afetar admin,
> auditoria e permissões. Rodar a suíte completa, incluindo
> `usuarios/test_ultimo_admin.py` e os testes de admin.

### 2.1 U-03 — `ativo` versus `is_active`

**Arquivos:** `usuarios/models.py`, `usuarios/forms.py`, `usuarios/admin.py`,
migração de dados em `usuarios/migrations/`, testes de usuários.

**Mudança proposta:**
- Definir `ativo` como campo canônico da aplicação.
- Sincronizar `is_active = ativo` no `save()` de `Usuario` (com comentário
  explicando a decisão).
- Ajustar o admin para não permitir divergência: manter `ativo` como único
  controle editável e deixar `is_active` read-only ou fora dos fieldsets.
  Atenção: `UserAdmin.fieldsets` inclui `is_active`; será preciso substituir
  o fieldset de permissões para não referenciar um campo removido.
- Migração de dados (RunPython, sem alteração de schema) para alinhar o
  estado existente com lógica conservadora:
  `ativo = is_active = (ativo AND is_active)`. Isso nunca reativa uma conta
  desativada por qualquer um dos dois lados.
- Documentar que `is_active` é espelho e não deve ser alterado diretamente.

**Testes:**
- Desativar pela tela de edição grava `ativo=False` e `is_active=False`.
- Reativar grava ambos `True`.
- Conta desativada não autentica na aplicação nem no admin.
- Admin não consegue criar divergência entre os campos.
- Migração: linhas `(True, False)` e `(False, True)` viram `(False, False)`.

**Risco:** alto se a migração reativar contas por engano. A lógica AND evita
isso. Revisar os dados de produção antes de aplicar:
`Usuario.objects.filter(ativo__ne=F('is_active'))` (ou `exclude`).

### 2.2 P-03 — Validação de telefone

**Arquivos:** `core/texto.py`, `pacientes/forms.py`, `usuarios/forms.py`,
`parceiros/forms.py` (conferir), testes de pacientes/usuários.

**Mudança proposta:**
- `normalizar_telefone` passa a devolver `''` quando a quantidade de dígitos
  não for 10 ou 11, em vez de devolver o texto original.
- `PacienteForm.clean_telefone` e `clean_telefone_responsavel` usam a função e
  rejeitam vazio/inválido com “Informe um telefone com DDD (10 ou 11 números)”.
- `UsuarioCriacaoForm` e `UsuarioEdicaoForm` passam a rejeitar telefone
  inválido com a mesma mensagem.
- `ParceiroForm` já valida 10/11 dígitos; apenas confirmar que a mudança da
  função não altera o comportamento.
- Não migrar dados antigos; a validação vale para novos cadastros e edições.
  Se houver telefones inválidos no banco, eles continuam visíveis, mas não
  geram link de WhatsApp (comportamento atual).

**Testes:**
- `(43) 99999-9999` e `43999999999` são aceitos e formatados.
- 9, 12 dígitos, letras e vazio são rejeitados.
- `telefone_responsavel` inválido rejeita o formulário do paciente.
- Telefone inválido de usuário rejeita criação/edição.
- Parceiro continua aceitando 10/11 e rejeitando o resto.

**Risco:** baixo. A mudança em `normalizar_telefone` afeta todos os call sites;
revisar cada um. O link de WhatsApp já usa `normalizar_numero_whatsapp`, que
continua independente.

### 2.3 U-04 — Exceção genérica em `criar_usuario`

**Arquivos:** `usuarios/views.py`, testes de usuários.

**Mudança proposta:**
- Importar `IntegrityError` e `logging`; criar `logger = logging.getLogger(__name__)`.
- Capturar apenas `IntegrityError` para a mensagem de username duplicado.
- Registrar `logger.exception('Falha ao criar usuário', extra={...})` sem
  senha nem dados sensíveis.
- Deixar outras exceções propagarem (erro 500), em vez de mascará-las.
- Manter `FalhaAuditoriaObrigatoria` sendo re-lançada.

**Testes:**
- `IntegrityError` no save adiciona erro em `username`.
- `ValueError` inesperado propaga e é registrado no logger.
- Criação normal continua funcionando e auditando.

**Risco:** baixo. O comportamento passa a expor erros reais; isso é desejado.

---

## Onda 3 — Datas e aniversários

> **Atenção GitNexus:** `Paciente` é classe **HIGH** (20 importadores
> diretos). P-04, P-05 e P-06 alteram modelo e views usados por dashboard,
> prontuários, WhatsApp e relatórios. `idade`, `aniversario_hoje` e
> `aniversario_esta_semana` aparecem como `UNKNOWN` no grafo porque são
> chamados por atributo nos templates — confirmar por grep e testes, não
> tratar como sem uso.

### 3.1 P-04 e R-06 — `timezone.localdate()`

**Arquivos:** `pacientes/models.py`, `pacientes/views.py`,
`pacientes/forms.py`, `prontuarios/forms.py`, testes de aniversários e
prontuários.

**Mudança proposta:**
- Substituir `date.today()` por `timezone.localdate()` em:
  - `Paciente.idade`, `aniversario_hoje`, `aniversario_esta_semana`;
  - dashboard, `_aniversariantes`, `registrar_lembrete`;
  - `clean_data_nascimento` de pacientes;
  - `ProntuarioForm` (max do campo e `clean_data_consulta`).
- Nos testes, trocar `date.today()` por `timezone.localdate()` quando a
  intenção for “hoje no fuso da aplicação”.
- Não alterar `date.today()` de testes que verificam data do sistema, se
  houver algum caso intencional.

**Testes:**
- Com `override_settings(TIME_ZONE='America/Sao_Paulo')` e `timezone.localdate`
  patcheado, o dashboard e o formulário usam a data local.
- Data de nascimento/consulta futura continua rejeitada.
- Nenhum `date.today()` sobra nos arquivos alterados (verificação por grep).

**Risco:** baixo. `timezone.localdate()` depende de `USE_TZ=True`; conferir
settings. Testes que usam `date.today()` podem ficar inconsistentes perto da
meia-noite; usar patch.

### 3.2 P-05 — Aniversário em 29/02

**Arquivos:** `pacientes/models.py`, `pacientes/views.py`,
`pacientes/test_aniversarios.py`.

**Mudança proposta:**
- Criar helper único, por exemplo
  `data_aniversario_no_ano(nascimento, ano)`:
  - 29/02 em ano não bissexto → 28/02;
  - demais datas → mês/dia originais.
- Usar o helper em `_aniversariantes`, `aniversario_hoje`,
  `aniversario_esta_semana` e, por consistência, em `idade`.
- Documentar a política (28/02) no código e no teste.

**Testes:**
- Nascido em 29/02/2000 aparece em 28/02/2026 (não bissexto).
- Aparece em 29/02/2028 (bissexto).
- Não aparece em 01/03/2026.
- A idade exibida em 28/02/2026 é a mesma que a regra de aniversário indica.

**Risco:** baixo, mas a política 28/02 versus 01/03 é uma decisão de produto.
Registrar no plano/commit.

### 3.3 P-06 — Consulta de aniversariantes

**Arquivos:** `pacientes/views.py`, testes de aniversários.

**Mudança proposta:**
- Filtrar no banco pelos pares `(mês, dia)` dos próximos 7/30 dias, em vez de
  carregar todos os pacientes ativos.
- Para 28/02 em ano não bissexto, incluir também `(2, 29)` no filtro.
- Aplicar `.only('pk', 'nome', 'data_nascimento', 'telefone',
  'telefone_responsavel')` depois de `pacientes_visiveis`, garantindo que os
  campos usados por `idade`, `link_whatsapp` e `telefone_destinatario`
  estejam carregados.
- Manter a ordenação atual por data e nome.

**Testes:**
- Paciente fora da janela não é retornado.
- Paciente dentro da janela é retornado.
- 29/02 continua funcionando conforme P-05.
- `assertNumQueries` constante para 1, 10 e 100 pacientes (sem N+1).
- Dashboard e página de aniversários continuam renderizando.

**Risco:** médio. `.only()` pode causar queries extras se o template acessar
outro campo; revisar o template e o helper de WhatsApp. O filtro por
mês/dia não usa índice; para o volume atual é aceitável, mas pode ser
otimizado depois com campos persistidos de mês/dia.

---

## Onda 4 — Prontuários

> **Atenção GitNexus:** `AnexoProntuario` é classe **HIGH** (16 importadores
> diretos). R-05 altera o fluxo de upload e R-04 altera o detalhe usado por
> auditoria e permissões da recepção. Rodar a suíte completa e revisar
> `prontuarios/test_anexos.py`, `test_permissoes_recepcao.py` e
> `auditoria/tests.py`.

### 4.1 R-05 — Arquivo órfão em upload de anexo

**Arquivos:** `prontuarios/views.py`, `prontuarios/test_anexos.py`.

**Mudança proposta:**
- Envolver o bloco de upload em `try/except` e, em qualquer exceção antes do
  commit, remover o arquivo já gravado com
  `anexo.arquivo.delete(save=False)`.
- Inicializar `anexo = None` antes do bloco para o cleanup ser seguro.
- Re-lançar a exceção original; não engolir `FalhaAuditoriaObrigatoria`.
- Se o `anexo.save()` falhar depois de gravar parcialmente, o cleanup também
  deve tentar remover o arquivo.
- Não usar `transaction.on_commit` para salvar o arquivo: o nome precisa
  existir na linha do banco antes do commit. O cleanup no except é suficiente
  para o fluxo atual.

**Testes:**
- `registrar_log` levantando exceção: nenhum `AnexoProntuario`, nenhuma
  `VersaoProntuario` e nenhum arquivo em `PRIVATE_MEDIA_ROOT`.
- `registrar_versao` levantando exceção: mesmo resultado.
- Upload válido continua gravando arquivo, anexo, versão e log.
- Remoção de anexo existente continua funcionando.

**Risco:** médio. O cleanup não pode mascarar a exceção original; usar
`try/except Exception` no cleanup e `logger.warning` se a remoção falhar.

### 4.2 R-04 — Paginação do histórico e dos anexos

**Arquivos:** `prontuarios/views.py`, `templates/prontuarios/detalhe_prontuario.html`,
`auditoria/views.py` (link), `auditoria/tests.py` ou testes de prontuários.

**Mudança proposta:**
- Paginar versões (10 por página) e anexos (10 por página) com parâmetros
  distintos (`pagina_versoes`, `pagina_anexos`).
- Calcular `_alteracoes` somente para as versões da página atual.
- Preservar o deep link da auditoria:
  - aceitar `?versao=<pk>` no detalhe;
  - localizar a página que contém a versão (contar versões mais recentes) e
    renderizar essa página;
  - atualizar o link da auditoria para
    `{% url 'detalhe_prontuario' prontuario.pk %}?versao={{ versao.pk }}#versao-{{ versao.pk }}`.
- No template, usar paginação inline com `{% querystring pagina_versoes=... %}`
  e `{% querystring pagina_anexos=... %}` (o partial atual só conhece `page`).
- Exibir contagem total (“x versões”, “y anexos”) para o usuário não achar
  que o histórico foi truncado.

**Testes:**
- 15 versões: página 1 mostra 10, página 2 mostra 5.
- 15 anexos: idem.
- Link da auditoria para uma versão antiga abre a página correta e contém o
  anchor `#versao-<pk>`.
- Diff não é calculado para versões fora da página (mock em `_alteracoes`).
- Detalhe sem paginação explícita continua mostrando a primeira página.

**Risco:** médio-alto. O deep link é o ponto mais delicado; testar
explicitamente. A ordenação deve ser determinística (`-criado_em`, `-pk`) para
o cálculo da página não variar.

---

## Onda 5 — Listas, busca e acessibilidade

### 5.1 P-07 — Busca só com espaços

**Arquivos:** `pacientes/views.py`, `pacientes/tests.py` (ou teste de lista).

**Mudança proposta:**
- `query = request.GET.get('q', '').strip()` em `_lista_pacientes`.
- Se `query` ficar vazio, não aplicar filtro e devolver a lista normal.

**Testes:**
- `?q=   ` retorna a mesma quantidade de `?q=`.
- `?q=  Nome  ` continua filtrando.
- O contexto `query` fica vazio quando só há espaços.

**Risco:** baixo.

### 5.2 F-03 — Detalhe do projeto

**Arquivos:** `financeiro/views.py`,
`templates/financeiro/detalhe_projeto.html`, testes financeiros.

**Mudança proposta:**
- Paginar contribuições e despesas (10 por página) com parâmetros distintos
  (`pagina_contribuicoes`, `pagina_despesas`).
- Ordenar por `-data`, `-pk`.
- Adicionar coluna de status nas duas tabelas e destacar cancelados
  (badge e/ou classe `table-secondary`), mantendo os totais que já excluem
  cancelados.
- Exibir aviso curto de que os totais consideram apenas recebidos/pagos.
- Preservar `?projeto=` nos links de “Nova” (já feito em F-05).

**Testes:**
- 12 contribuições: 10 na página 1, 2 na página 2.
- 12 despesas: idem.
- Cancelado aparece com status e não entra no total.
- Totais continuam iguais aos atuais.
- Links de paginação preservam os demais filtros da URL.

**Risco:** baixo-médio. A paginação de duas listas com parâmetros distintos
exige cuidado no template; testar navegação cruzada.

### 5.3 PA-03 — Detalhe do parceiro

**Arquivos:** `parceiros/views.py`,
`templates/parceiros/detalhe_parceiro.html`, testes de parceiros.

**Mudança proposta:**
- Paginar `contribuicoes` (10 por página) com `page`.
- Ordenar por `-data`, `-pk`.
- Reutilizar o partial de paginação; a coluna de status já existe no template.

**Testes:**
- 12 contribuições: 10 na página 1, 2 na página 2.
- Página 2 preserva o parceiro correto.
- Parceiro sem contribuições continua com a mensagem vazia.

**Risco:** baixo.

### 5.4 G-03 — Acessibilidade dos controles

**Arquivos:** `templates/base.html`,
`templates/usuarios/lista_usuarios.html`,
`templates/prontuarios/detalhe_prontuario.html`,
`templates/pacientes/lista_pacientes.html`, `static/js/main.js`, testes de
template.

**Mudança proposta:**
- `base.html`:
  - toggle da sidebar com `aria-label="Abrir menu"`, `aria-expanded` e
    `aria-controls="sidebar-wrapper"`;
  - botões `btn-close` dos alertas com `aria-label="Fechar"`;
  - atualizar `aria-expanded` no JS ao abrir/fechar.
- `lista_usuarios.html`: `aria-label` nos links de editar e redefinir senha
  (o `title` não substitui o rótulo acessível).
- `detalhe_prontuario.html`:
  - `aria-label` nos botões de baixar e remover anexo;
  - `<label>` (visível ou `visually-hidden`) para `form.arquivo` e
    `form.motivo`;
  - `aria-label` no botão de enviar, se necessário.
- `lista_pacientes.html`:
  - `<label for="busca-pacientes" class="visually-hidden">Buscar pacientes</label>`;
  - `id="busca-pacientes"` no input;
  - `aria-label="Buscar"` no botão de lupa.
- Fazer uma varredura final por `<i class=` dentro de `<a>`/`<button>` sem
  texto ou `aria-label` em todos os templates.

**Testes:**
- `assertContains` para os `aria-label` e `aria-expanded` principais.
- Teste manual de teclado: Tab até o toggle, Enter abre/fecha; leitor de tela
  anuncia os botões de ícone.
- Não há teste automatizado de acessibilidade no projeto; a verificação
  manual é obrigatória.

**Risco:** baixo. Mudanças de template podem afetar layout; validar
visualmente as telas de login, dashboard, lista de usuários, detalhe de
prontuário e lista de pacientes.

---

## 2. Dependências e cuidados transversais

- **U-03 antes de U-06?** Não. U-06 primeiro porque mexe na regra de último
  admin; U-03 depois aproveita a regra estável.
- **P-05 depende de P-04?** Conceitualmente sim: ambos usam a data local.
  Fazer P-04/R-06 primeiro.
- **P-06 depende de P-05:** o filtro de banco precisa da mesma regra de 29/02.
- **R-04 depende de R-05?** Não, mas R-05 é integridade e deve vir antes de
  mexer no fluxo de anexos.
- **G-03 por último:** toca muitos templates e pode conflitar com F-03/PA-03;
  fazer depois das mudanças de lista.
- **Migrações:** apenas U-03 deve gerar migração de dados. As demais ondas
  não devem gerar schema novo; se `makemigrations --check` acusar mudança,
  parar e investigar.
- **Dados de QA:** não usar o `db.sqlite3` de QA para testes destrutivos.
  A suíte usa SQLite em memória; para QA manual, usar banco descartável ou
  criar dados identificados e removê-los somente com autorização.
- **GitNexus:** rodar `impact` antes de editar cada símbolo e
  `detect_changes` antes de qualquer commit.

## 3. Validação por onda

```powershell
$env:ACESSO_RESTRITO_ATIVO='False'
.\.venv-sqa\Scripts\python.exe manage.py test <apps da onda> -v 1
.\.venv-sqa\Scripts\python.exe manage.py test -v 1
.\.venv-sqa\Scripts\python.exe manage.py check
.\.venv-sqa\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv-sqa\Scripts\ruff.exe check <arquivos alterados>
```

Critérios de conclusão por onda:
- testes da onda e suíte completa verdes;
- `check` sem problemas;
- `makemigrations --check --dry-run` sem mudanças inesperadas;
- Ruff sem novos achados (os `SIM117`/`E501` antigos não contam como novos);
- nenhuma alteração fora do escopo da onda;
- revisão manual das telas afetadas quando a mudança for visual.

## 4. Fora de escopo

- Reabrir PA-02 (já corrigido).
- Alterar a política de acesso da recepção a relatórios/prontuários.
- Criar migração para os snapshots de auditoria (já resolvido em AU-03).
- Reprocessar fotos antigas (P-08) sem decisão explícita.
- Substituir SQLite por PostgreSQL ou configurar CI.
