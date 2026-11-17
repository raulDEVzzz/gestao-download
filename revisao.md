# Revisão de código — branch `main`

Revisão estática por lotes, sem alteração de código. Achados já corrigidos na branch anterior (acesso da recepção a relatórios e guards de leitura/escrita de prontuário) não são repetidos.

## Status de correção

**Status em 17/11/2026:** os **46 achados** desta revisão foram corrigidos. O texto
original foi mantido como registro histórico e cada achado recebeu uma linha de
status com o commit da correção. Mapa por commit:

| Commit | Achados |
|---|---|
| `1325111` | U-01, U-02, U-05, AU-02 |
| `ea1990b` | P-02 |
| `6f03f7b` | F-01 |
| `e936cb8` | R-01, R-02, PA-02 |
| `de1add8` | C-01, C-03 |
| `31d7fd9` | C-02, C-04, C-05 |
| `acf79fd` | F-02, F-04 |
| `39e084b` | P-01, PA-01 |
| `ad50051` | G-01, G-02, F-05, R-07 |
| `2a0ece6` | U-07, U-08, U-09, C-06 |
| `a9f6202` | R-03, AU-01, AU-03, AU-04, AU-05 |
| `c5c0528` | P-08, U-06 |
| `c02628e` | U-03, P-03, U-04 |
| `1658b2a` | P-04, R-06, P-05, P-06 |
| `4f643d8` | R-04, R-05 |
| `a14f791` | P-07, F-03, PA-03, G-03 |

## Lote 1 — usuarios (views, forms, urls, models, middleware)

### U-01 — Alta
- **Arquivo:linha:** `usuarios/views.py:86-94`
- **Problema:** A view `redefinir_senha` permite que qualquer usuário com perfil `admin` redefina a senha de qualquer conta, inclusive `master` e superusuários do Django admin.
- **Impacto:** escalada vertical de privilégio: um administrador de aplicação pode assumir uma conta `master`/superusuário e obter acesso ao Django admin, que tem poder irrestrito sobre os dados.
- **Sugestão:** restringir a redefinição de contas `is_superuser`/`is_master` a outro `master` (ou exigir confirmação reforçada); registrar a ação na auditoria; nunca exibir o botão para contas acima do perfil do solicitante.
- **Status:** ✅ Corrigido em `1325111` (17/11/2026).

### U-02 — Média
- **Arquivo:linha:** `usuarios/views.py:86-97`, `usuarios/views.py:131-162`
- **Problema:** Criação, edição, desativação e redefinição de senha de usuários não geram registro de auditoria.
- **Impacto:** não é possível saber quem criou, alterou perfil, desativou ou trocou a senha de uma conta, prejudicando investigação de incidentes e conformidade.
- **Sugestão:** adicionar ações de auditoria para gestão de usuários e registrar `registrar_log(...)` com o usuário afetado e os campos alterados (sem senhas), dentro da mesma transação da alteração.
- **Status:** ✅ Corrigido em `1325111` (17/11/2026).

### U-03 — Baixa
- **Arquivo:linha:** `usuarios/forms.py:112-147` e `usuarios/models.py:45`
- **Problema:** O formulário de edição controla apenas `ativo`, enquanto o Django usa `is_active`; desativar pela interface deixa `is_active=True`.
- **Impacto:** duas fontes de verdade para a mesma situação. Hoje o middleware cobre a maioria dos casos, mas verificações futuras, comandos, admin e integrações que usem `is_active` continuam tratando a conta como habilitada.
- **Sugestão:** unificar em `is_active` (ou sincronizar os dois campos no `save()`/formulário) e migrar os dados existentes.
- **Status:** ✅ Corrigido em `c02628e` (17/11/2026).

### U-04 — Baixa
- **Arquivo:linha:** `usuarios/views.py:139-144`
- **Problema:** `criar_usuario` captura `Exception` genérica (com variável `e` não utilizada) e converte qualquer erro em “nome de usuário já existe”.
- **Impacto:** erros de banco, validação ou programação são mascarados e o usuário recebe um diagnóstico incorreto; não há log do erro real.
- **Sugestão:** capturar apenas `IntegrityError` (e, se necessário, `ValidationError`), registrar o erro com `logger.exception` e manter a mensagem específica para duplicidade.
- **Status:** ✅ Corrigido em `c02628e` (17/11/2026).

### U-05 — Baixa
- **Arquivo:linha:** `usuarios/forms.py:126-128`
- **Problema:** O parâmetro `solicitante` é recebido por `UsuarioEdicaoForm` e nunca utilizado.
- **Impacto:** código morto e falsa impressão de que há validação sobre quem edita quem; regras de autoedição/privilegio não são aplicadas no formulário.
- **Sugestão:** usar `solicitante` para as regras pretendidas (por exemplo, impedir que um admin altere perfil de `master`) ou remover o parâmetro.
- **Status:** ✅ Corrigido em `1325111` (17/11/2026).

## Lote 2 — usuarios (admin, regras, seguranca, comando)

### U-06 — Baixa
- **Arquivo:linha:** `usuarios/regras.py:18-29`
- **Problema:** `validar_ultimo_administrador` faz verificação seguida de alteração sem transação/bloqueio; dois administradores podem se rebaixar simultaneamente e ambos passarem na checagem.
- **Impacto:** condição de corrida pode deixar o sistema sem nenhum administrador ativo, exigindo recuperação manual no banco.
- **Sugestão:** executar a validação e o `save()` dentro de `transaction.atomic()` com `select_for_update()` sobre os administradores ativos, ou criar uma constraint/rotina de recuperação documentada.
- **Status:** ✅ Corrigido em `c5c0528` (17/11/2026).

### U-07 — Baixa
- **Arquivo:linha:** `usuarios/seguranca.py:72-76` e `usuarios/seguranca.py:92-101`
- **Problema:** O login bem-sucedido zera apenas as falhas do escopo `usuario`, nunca as do escopo `ip`; em rede compartilhada (NAT da ONG) todos usam o mesmo IP.
- **Impacto:** 20 falhas de qualquer pessoa atrás do mesmo IP bloqueiam todos os usuários por 15 minutos, e um login válido não limpa o contador.
- **Sugestão:** resetar também o escopo `ip` no sucesso (ou ao menos reduzir o contador), e considerar bloquear por combinação `usuário+IP` para reduzir o efeito sobre a equipe inteira.
- **Status:** ✅ Corrigido em `2a0ece6` (17/11/2026).

### U-08 — Baixa
- **Arquivo:linha:** `usuarios/seguranca.py:42-57` e `usuarios/seguranca.py:111-119`
- **Problema:** `falhas` nunca decai sozinho; só é zerado em login bem-sucedido ou pelo comando `limpar_tentativas_login`, que não tem agendamento no repositório.
- **Impacto:** erros de digitação acumulados ao longo de meses podem disparar bloqueios de 1h/24h sem relação com um ataque; sem cron, o contador fica indefinidamente.
- **Sugestão:** expirar o contador quando `ultima_falha` for mais antiga que a janela de observação (por exemplo, 15 minutos) e documentar/agendar a limpeza periódica.
- **Status:** ✅ Corrigido em `2a0ece6` (17/11/2026).

### U-09 — Baixa
- **Arquivo:linha:** `usuarios/management/commands/limpar_tentativas_login.py:8-12`
- **Problema:** O comando aceita `--dias` sem validar valores negativos ou zero.
- **Impacto:** `--dias -1` move o limite para o futuro e apaga todo o histórico de tentativas, inclusive bloqueios ativos; um erro de operação pode desativar a proteção de força bruta.
- **Sugestão:** validar `dias >= 1` no `add_arguments`/`handle` e recusar valores inválidos com `CommandError`.
- **Status:** ✅ Corrigido em `2a0ece6` (17/11/2026).

## Lote 3 — pacientes (views, models, forms, urls, permissoes)

### P-01 — Média
- **Arquivo:linha:** `pacientes/admin.py:9-18` e `pacientes/models.py:26`
- **Problema:** O formulário do Django admin não aplica as validações de CPF e data de nascimento do formulário da aplicação, e um CPF em branco é gravado como string vazia em vez de `NULL`.
- **Impacto:** o admin consegue gravar CPF inválido ou data futura; além disso, como `cpf` é `unique`, o segundo paciente cadastrado pelo admin sem CPF falha com erro de unicidade, enquanto pelo formulário da aplicação (que grava `NULL`) isso não acontece.
- **Sugestão:** reutilizar/estender `PacienteForm` no admin (ou mover `clean_cpf`/`clean_data_nascimento` para validators do model) e normalizar CPF vazio para `None`.
- **Status:** ✅ Corrigido em `39e084b` (17/11/2026).

### P-02 — Média
- **Arquivo:linha:** `pacientes/views.py:318-321`, `pacientes/views.py:338-341`, `pacientes/views.py:357-362`, `pacientes/views.py:373-375`
- **Problema:** Criação, edição, arquivamento e reativação de pacientes não geram registro de auditoria.
- **Impacto:** alterações em CPF, endereço, telefone, responsável e situação do paciente ficam sem autor e sem histórico, dificultando investigação de erros e conformidade com LGPD.
- **Sugestão:** criar ações de auditoria para cadastro de paciente (com diff dos campos alterados, sem conteúdo clínico) e registrar dentro da mesma transação da alteração.
- **Status:** ✅ Corrigido em `ea1990b` (17/11/2026).

### P-03 — Baixa
- **Arquivo:linha:** `core/texto.py:9-16`, `pacientes/forms.py:71-75`
- **Problema:** `normalizar_telefone` devolve o texto original quando a quantidade de dígitos não é 10 ou 11, e `telefone_responsavel` não possui `clean_*`; portanto qualquer texto é aceito como telefone.
- **Impacto:** cadastros com telefone inválido passam na validação, o link de WhatsApp e os lembretes de aniversário deixam de funcionar e os dados ficam inconsistentes.
- **Sugestão:** validar que o telefone tenha 10 ou 11 dígitos (DDD + número) e aplicar a mesma normalização a `telefone`, `telefone_responsavel` e ao telefone de usuário.
- **Status:** ✅ Corrigido em `c02628e` (17/11/2026).

### P-04 — Baixa
- **Arquivo:linha:** `pacientes/views.py:38`, `pacientes/views.py:57`, `pacientes/views.py:105` e `pacientes/models.py:84-99`
- **Problema:** Datas de aniversário, idade e registro de lembrete usam `date.today()` (data do sistema operacional) em vez de `timezone.localdate()`.
- **Impacto:** se o servidor estiver em UTC ou outro fuso, o painel de aniversários e a idade viram um dia antes/depois do horário de Brasília, podendo registrar lembrete no ano errado.
- **Sugestão:** usar `django.utils.timezone.localdate()` em todos os cálculos de data ligados ao fuso `America/Sao_Paulo`.
- **Status:** ✅ Corrigido em `1658b2a` (17/11/2026).

### P-05 — Baixa
- **Arquivo:linha:** `pacientes/views.py:58-63`
- **Problema:** A lista de aniversariantes compara mês/dia exatos; em anos não bissextos não existe 29/02, então pacientes nascidos nessa data nunca aparecem.
- **Impacto:** 3 de cada 4 anos esses pacientes ficam fora do painel e não recebem o lembrete de aniversário.
- **Sugestão:** tratar 29/02 como 28/02 (ou 01/03) em anos não bissextos, com teste específico.
- **Status:** ✅ Corrigido em `1658b2a` (17/11/2026).

### P-06 — Baixa
- **Arquivo:linha:** `pacientes/views.py:60-72`
- **Problema:** `_aniversariantes` carrega todos os pacientes ativos visíveis e calcula o aniversário em Python a cada abertura do painel.
- **Impacto:** consumo de memória e tempo proporcional ao total de pacientes; em base maior o dashboard e a página de aniversários ficam lentos.
- **Sugestão:** filtrar no banco pelos pares mês/dia do período (ou por faixa de datas) e limitar os campos com `only()`/`values()`.
- **Status:** ✅ Corrigido em `1658b2a` (17/11/2026).

### P-07 — Baixa
- **Arquivo:linha:** `pacientes/views.py:243-271`
- **Problema:** Uma busca composta apenas por espaços entra no bloco `if query`, gera `termo_normalizado` vazio e resulta em lista vazia em vez de não filtrar.
- **Impacto:** o usuário que digita um espaço e pesquisa vê “nenhum paciente encontrado”, embora existam pacientes.
- **Sugestão:** usar `query = request.GET.get('q', '').strip()` antes de decidir se o filtro será aplicado.
- **Status:** ✅ Corrigido em `a14f791` (17/11/2026).

### P-08 — Baixa
- **Arquivo:linha:** `pacientes/arquivos.py:24-41`
- **Problema:** A validação da foto verifica extensão e tamanho, mas não limita dimensões nem remove metadados EXIF.
- **Impacto:** fotos de crianças podem carregar geolocalização e outros metadados para o armazenamento privado, e imagens com dimensões enormes podem causar consumo excessivo ao serem abertas.
- **Sugestão:** abrir a imagem com Pillow, limitar largura/altura, converter para RGB e salvar uma versão sem EXIF antes de gravar.
- **Status:** ✅ Corrigido em `c5c0528` (17/11/2026).

## Lote 4 — prontuarios (views, models, forms, arquivos, auditoria, admin)

### R-01 — Média
- **Arquivo:linha:** `prontuarios/relatorios.py:67-77`
- **Problema:** O relatório clínico não inclui o campo “Queixa principal” (`queixa_principal`) entre os dados exportados de cada consulta.
- **Impacto:** o documento oficial entregue à família/profissional omite o motivo da consulta, que é parte relevante do registro clínico; a informação existe no sistema, mas não no PDF/DOCX.
- **Sugestão:** adicionar `('Queixa principal', registro.queixa_principal)` em `_campos_registro` e cobrir com teste de conteúdo do PDF/DOCX.
- **Status:** ✅ Corrigido em `e936cb8` (17/11/2026).

### R-02 — Média
- **Arquivo:linha:** `prontuarios/relatorios.py:194-212`
- **Problema:** Cada registro inteiro é envolvido em `KeepTogether`; quando um atendimento longo (várias evoluções) ultrapassa a altura de uma página, o ReportLab não consegue dividir o bloco.
- **Impacto:** a geração do PDF pode falhar com `LayoutError` justamente em prontuários com histórico mais detalhado, retornando erro 500 ao usuário.
- **Sugestão:** manter `KeepTogether` apenas para o cabeçalho da consulta e o primeiro parágrafo, deixando os demais parágrafos fluírem entre páginas; adicionar teste com texto maior que uma página.
- **Status:** ✅ Corrigido em `e936cb8` (17/11/2026).

### R-03 — Baixa
- **Arquivo:linha:** `prontuarios/models.py:62-63` e `prontuarios/models.py:133-139`
- **Problema:** A imutabilidade de `Prontuario` e `VersaoProntuario` é garantida apenas sobrescrevendo `save()`/`delete()` de instância; `QuerySet.update()` e `QuerySet.delete()` continuam disponíveis.
- **Impacto:** qualquer código, shell, comando de manutenção ou futura tela pode apagar/alterar registros clínicos em massa, contornando a proteção e a auditoria.
- **Sugestão:** criar manager/queryset que bloqueie `update()`/`delete()` nesses modelos (ou usar gatilhos/constraints no banco) e manter o admin somente leitura.
- **Status:** ✅ Corrigido em `a9f6202` (17/11/2026).

### R-04 — Baixa
- **Arquivo:linha:** `prontuarios/views.py:119-124`
- **Problema:** A tela de detalhe carrega todas as versões e todos os anexos do prontuário e monta o diff completo de cada versão antes de renderizar, sem paginação.
- **Impacto:** em prontuários com muitos anos de edições, a página fica lenta e transfere grande volume de conteúdo clínico de uma só vez.
- **Sugestão:** paginar o histórico de versões (ou carregar o diff sob demanda) e limitar a quantidade de anexos exibidos por vez.
- **Status:** ✅ Corrigido em `4f643d8` (17/11/2026).

### R-05 — Baixa
- **Arquivo:linha:** `prontuarios/views.py:146-174`
- **Problema:** O arquivo do anexo é gravado no storage durante a transação, antes do commit; se `registrar_versao`/`registrar_log` ou o commit falharem, o banco desfaz o registro mas o arquivo permanece no disco.
- **Impacto:** arquivos clínicos órfãos, sem vínculo com prontuário, acumulam-se no armazenamento privado e dificultam retenção/expurgo.
- **Sugestão:** salvar o arquivo após o commit (ou registrar um `on_commit`/limpeza em caso de exceção), removendo o arquivo se a transação não concluir.
- **Status:** ✅ Corrigido em `4f643d8` (17/11/2026).

### R-06 — Baixa
- **Arquivo:linha:** `prontuarios/forms.py:48` e `prontuarios/forms.py:61-64`
- **Problema:** A data máxima de consulta e a validação de data futura usam `date.today()` em vez de `timezone.localdate()`.
- **Impacto:** em servidor com fuso diferente de `America/Sao_Paulo`, o formulário pode rejeitar ou aceitar a data errada na virada do dia.
- **Sugestão:** usar `django.utils.timezone.localdate()` também no formulário de prontuário.
- **Status:** ✅ Corrigido em `1658b2a` (17/11/2026).

## Lote 5 — financeiro (views, models, forms, services, urls, admin)

### F-01 — Média
- **Arquivo:linha:** `financeiro/views.py:99-105`, `financeiro/views.py:193-241`, `financeiro/views.py:279-327`
- **Problema:** Criação, edição e cancelamento de projetos, contribuições e despesas não geram registro de auditoria da aplicação.
- **Impacto:** alterações de valor, status, doador, fornecedor ou cancelamentos não têm autor, data ou motivo rastreáveis, dificultando detectar fraude/erro e prestar contas.
- **Sugestão:** criar ações de auditoria financeira e registrar, na mesma transação, autor, valores anterior/novo e motivo do cancelamento; nunca permitir cancelamento sem justificativa.
- **Status:** ✅ Corrigido em `6f03f7b` (17/11/2026).

### F-02 — Média
- **Arquivo:linha:** `financeiro/views.py:218-230` e `financeiro/views.py:303-316`
- **Problema:** Contribuições e despesas canceladas continuam editáveis, inclusive para voltar o status para “recebido”/“pago” ou alterar o valor, sem qualquer bloqueio ou Trilha de ajuste.
- **Impacto:** um lançamento cancelado pode ser reaberto ou ter o valor modificado silenciosamente, comprometendo a integridade dos relatórios financeiros e a confiança no histórico.
- **Sugestão:** bloquear edição de registros cancelados (ou exigir estorno/ajuste auditado), validar a transição de status e registrar o motivo da reabertura.
- **Status:** ✅ Corrigido em `acf79fd` (17/11/2026).

### F-03 — Baixa
- **Arquivo:linha:** `financeiro/views.py:113-127` e `templates/financeiro/detalhe_projeto.html:108-149`
- **Problema:** A página de detalhe do projeto carrega todas as contribuições e despesas, sem paginação e sem indicar o status de cada lançamento.
- **Impacto:** projetos com muitos lançamentos ficam lentos; como os totais excluem cancelados mas a tabela mostra todos os registros, o usuário pode interpretar valores cancelados como parte do total.
- **Sugestão:** paginar/filtrar as listas, exibir a coluna de status e separar visualmente cancelados dos lançamentos válidos.
- **Status:** ✅ Corrigido em `a14f791` (17/11/2026).

### F-04 — Baixa
- **Arquivo:linha:** `financeiro/models.py:75-78` e `financeiro/models.py:147-150`
- **Problema:** A positividade de `valor` (e de `orcamento_previsto`) é garantida apenas por validators de formulário/modelo, sem `CheckConstraint` no banco.
- **Impacto:** importações, shell, comandos ou futuras APIs podem gravar valores zero/negativos, gerando somas e saldos incorretos.
- **Sugestão:** adicionar `CheckConstraint` de `valor > 0` e `orcamento_previsto >= 0` na migração, mantendo os validators para mensagens amigáveis.
- **Status:** ✅ Corrigido em `acf79fd` (17/11/2026).

## Lote 6 — parceiros (views, models, forms, documentos, urls, admin)

### PA-01 — Média
- **Arquivo:linha:** `parceiros/admin.py:6-14` e `parceiros/models.py:49-54`
- **Problema:** O admin usa o `ModelForm` padrão, que valida unicidade antes de `Parceiro.save()` normalizar o documento; um CPF/CNPJ digitado sem máscara não é comparado com o valor já formatado no banco.
- **Impacto:** ao cadastrar um documento já existente em formato diferente, o admin pode passar pela validação de formulário e falhar com `IntegrityError` (erro 500) no `save`, em vez de mostrar “documento já cadastrado”.
- **Sugestão:** usar `ParceiroForm` (ou um `clean_documento` equivalente) no admin, normalizando o documento antes da validação de unicidade.
- **Status:** ✅ Corrigido em `39e084b` (17/11/2026).

### PA-02 — Média
- **Arquivo:linha:** `parceiros/views.py:60-101`
- **Problema:** Criação, edição e desativação/reativação de parceiros não geram registros de auditoria.
- **Impacto:** não se sabe quem alterou dados bancários/contratuais, contato ou situação de um parceiro, nem quando ele foi desativado; isso dificulta auditoria e resposta a incidentes.
- **Sugestão:** adicionar ações de auditoria para parceiros, registrando autor, campos alterados e motivo da desativação.
- **Status:** ✅ Corrigido em `e936cb8` (17/11/2026).

### PA-03 — Baixa
- **Arquivo:linha:** `parceiros/views.py:56`
- **Problema:** O detalhe do parceiro carrega todo o histórico de contribuições sem paginação.
- **Impacto:** parceiros com muitos lançamentos tornam a página lenta e transferem todo o histórico de uma vez.
- **Sugestão:** paginar as contribuições no detalhe do parceiro e/ou limitar aos últimos lançamentos com link para a lista filtrada.
- **Status:** ✅ Corrigido em `a14f791` (17/11/2026).

## Lote 7 — core (settings, urls, acesso, texto) e auditoria (views, models, services, urls, admin)

### C-01 — Média
- **Arquivo:linha:** `core/urls.py:5`
- **Problema:** O Django Admin fica exposto em `/admin/` como segunda porta de autenticação, sem o bloqueio por tentativas e sem registro em `LogAuditoria` usados no login da aplicação.
- **Impacto:** contas staff/superuser podem ser atacadas por força bruta sem throttling, e logins (inclusive falhas) feitos pelo admin não aparecem na trilha de auditoria revisada pelos administradores.
- **Sugestão:** desabilitar o admin em produção quando não for indispensável, restringi-lo por IP/rede no proxy e alinhar o login do admin ao `usuarios.seguranca` (bloqueio progressivo) e ao `auditoria.services.registrar`, registrando sucesso e falha.
- **Status:** ✅ Corrigido em `de1add8` (17/11/2026).

### C-02 — Média
- **Arquivo:linha:** `core/settings.py:112-124`
- **Problema:** `DATABASE_URL` é interpretada com `urllib.parse.urlparse`, mas usuário, senha e nome do banco não passam por `urllib.parse.unquote`.
- **Impacto:** credenciais com caracteres especiais codificados na URL (por exemplo `%40` para `@`, `%3A` para `:`, `%2F` para `/`) chegam ao driver ainda codificadas, causando falha de autenticação ou conexão ao banco errado em produção.
- **Sugestão:** aplicar `unquote()` em `url.username`, `url.password` e `url.path[1:]` e adicionar teste com senha contendo `@`, `:` e `%`.
- **Status:** ✅ Corrigido em `31d7fd9` (17/11/2026).

### C-03 — Média
- **Arquivo:linha:** `usuarios/seguranca.py:18-24`
- **Problema:** Quando `REMOTE_ADDR` está em `TRUSTED_PROXIES`, `obter_ip()` devolve o primeiro endereço de `X-Forwarded-For`, que é justamente o trecho que o cliente pode enviar.
- **Impacto:** se o proxy usar o padrão `$proxy_add_x_forwarded_for` (anexa o IP real ao final), um atacante pode forjar o primeiro item para burlar a restrição por rede dos profissionais e o bloqueio de login por IP.
- **Sugestão:** confiar apenas no endereço acrescentado pelo proxy (por exemplo, percorrer a cadeia da direita para a esquerda descartando os proxies confiáveis) ou exigir que o proxy sobrescreva `X-Forwarded-For`; documentar a configuração esperada.
- **Status:** ✅ Corrigido em `de1add8` (17/11/2026).

### C-04 — Baixa
- **Arquivo:linha:** `core/settings.py:50-55`
- **Problema:** `SECURE_HSTS_SECONDS` assume 1 ano por padrão sempre que `DEBUG=False`, independentemente de `SECURE_SSL_REDIRECT` estar desabilitado.
- **Impacto:** em uma instalação interna servida por HTTP (com `SECURE_SSL_REDIRECT=False`), o navegador ainda recebe HSTS de um ano e passa a forçar HTTPS, deixando o sistema inacessível e difícil de reverter para os usuários que já acessaram.
- **Sugestão:** derivar o padrão de HSTS de `SECURE_SSL_REDIRECT` (ou usar `0` quando o redirect estiver desligado) e começar com `max-age` curto antes de elevar para um ano.
- **Status:** ✅ Corrigido em `31d7fd9` (17/11/2026).

### C-05 — Baixa
- **Arquivo:linha:** `core/settings.py:126-132`
- **Problema:** Sem `DATABASE_URL`, o sistema cai silenciosamente para SQLite mesmo em produção, embora `SECRET_KEY` e `ALLOWED_HOSTS` sejam obrigatórios e falhem rápido.
- **Impacto:** um deploy esquecido de variável de ambiente passa a gravar em `db.sqlite3`, com bloqueios de escrita, backup e integridade inadequados para uso concorrente, sem nenhum aviso no startup.
- **Sugestão:** exigir `DATABASE_URL` quando `DEBUG=False` (ou uma flag explícita `ALLOW_SQLITE=True`) e registrar claramente o backend escolhido no startup.
- **Status:** ✅ Corrigido em `31d7fd9` (17/11/2026).

### C-06 — Baixa
- **Arquivo:linha:** `core/acesso.py:32-40` e `core/acesso.py:54-68`
- **Problema:** Configurações inválidas de horário e de rede são descartadas em silêncio; além disso, faixas com início maior que o fim são substituídas por 08:00–18:00.
- **Impacto:** um erro de digitação em `ACESSO_HORARIO_*` ou `ACESSO_REDES_PERMITIDAS` não gera alerta e pode liberar/blockear acessos em horário ou rede diferentes do pretendido; turnos noturnos não podem ser configurados.
- **Sugestão:** validar os valores no startup e lançar `ImproperlyConfigured` (como já é feito com `SECRET_KEY`), além de suportar explicitamente faixas que atravessam a meia-noite ou documentar que não são suportadas.
- **Status:** ✅ Corrigido em `2a0ece6` (17/11/2026).

### AU-01 — Baixa
- **Arquivo:linha:** `auditoria/models.py:71-77`
- **Problema:** A imutabilidade de `LogAuditoria` é garantida apenas em `save()`/`delete()` de instância; `QuerySet.update()` e `QuerySet.delete()` continuam funcionando.
- **Impacto:** shell, comandos de manutenção ou código futuro podem alterar ou apagar registros de auditoria em massa, comprometendo a trilha usada em investigações e prestação de contas.
- **Sugestão:** criar manager/queryset que bloqueie `update()`/`delete()` e, para defesa em profundidade, restringir privilégios do usuário do banco ou usar gatilho que impeça `UPDATE`/`DELETE` na tabela.
- **Status:** ✅ Corrigido em `a9f6202` (17/11/2026).

### AU-02 — Baixa
- **Arquivo:linha:** `auditoria/services.py:10-21`
- **Problema:** `registrar()` captura qualquer exceção e apenas grava um `warning`, retornando `None`.
- **Impacto:** uma falha de banco, migração ou schema pode fazer eventos sensíveis (visualização de prontuário, download de anexo, tentativa de login) desaparecerem da trilha sem que ninguém seja alertado.
- **Sugestão:** restringir a captura às falhas esperadas, enviar o erro para monitoramento/alerta (Sentry, e-mail, métrica) e, para ações críticas, considerar falhar a operação em vez de seguir sem auditoria.
- **Status:** ✅ Corrigido em `1325111` (17/11/2026).

### AU-03 — Baixa
- **Arquivo:linha:** `auditoria/models.py:37-53`
- **Problema:** `usuario` e `paciente` usam `on_delete=PROTECT`, então qualquer usuário ou paciente com pelo menos um log jamais pode ser excluído.
- **Impacto:** impede corrigir cadastros duplicados/errados e atende mal a pedidos de eliminação de dados (LGPD), incentivando desativar ou contornar a proteção em vez de tratá-la.
- **Sugestão:** usar `SET_NULL` e preservar em `detalhes` um identificador/nome no momento do evento, ou prever rotina de anonimização que mantenha a integridade da trilha sem impedir o expurgo.
- **Status:** ✅ Corrigido em `a9f6202` (17/11/2026).

### AU-04 — Baixa
- **Arquivo:linha:** `auditoria/views.py:50-58`
- **Problema:** `parse_date` inválido retorna `None` e o filtro de data é simplesmente ignorado, sem aviso ao usuário.
- **Impacto:** um erro de digitação na data faz a tela exibir todo o histórico como se o filtro tivesse sido aplicado, podendo levar o administrador a concluir errado que não houve eventos no período.
- **Sugestão:** validar o formato e devolver mensagem de erro (ou 400) quando a data for inválida, mantendo o valor digitado no formulário.
- **Status:** ✅ Corrigido em `a9f6202` (17/11/2026).

### AU-05 — Baixa
- **Arquivo:linha:** `auditoria/views.py:65-66`
- **Problema:** Os filtros carregam todos os usuários e todos os pacientes do sistema para montar os `<select>` da página, sem busca ou limite.
- **Impacto:** com milhares de pacientes, cada abertura da auditoria transfere e renderiza a lista inteira, deixando a página lenta e pesada para uma tela restrita a administradores.
- **Sugestão:** trocar os selects por busca por nome/ID (autocomplete) ou limitar as opções aos registros que aparecem nos logs, mantendo o filtro por texto já aceito pela view.
- **Status:** ✅ Corrigido em `a9f6202` (17/11/2026).

## Lote 8 — templates: base, partials e usuários

### G-01 — Baixa
- **Arquivo:linha:** `templates/partials/paginacao.html:3-5`; usado em `templates/financeiro/lista_contribuicoes.html:126`, `templates/financeiro/lista_despesas.html:125`, `templates/financeiro/lista_projetos.html:108` e `templates/parceiros/lista_parceiros.html:111`
- **Problema:** Os links de paginação montam apenas `?page=N` e descartam todos os filtros ativos da URL.
- **Impacto:** ao avançar para a página 2, o usuário volta a ver registros sem o filtro de data/status/projeto/parceiro aplicado, podendo interpretar a lista como se ainda estivesse filtrada; em telas financeiras isso também confunde a conferência de valores.
- **Sugestão:** usar `{% querystring page=... %}` (Django 5.1+) ou reconstruir a query preservando `request.GET` sem a chave `page`, como já é feito manualmente em `pacientes/lista_pacientes.html` e `auditoria/lista_auditoria.html`.
- **Status:** ✅ Corrigido em `ad50051` (17/11/2026).

### G-02 — Baixa
- **Arquivo:linha:** `templates/base.html:153` e `templates/base.html:167`
- **Problema:** O CSS é montado com `alert-{{ message.tags }}`; mensagens criadas com `messages.error` têm tag `error`, mas o Bootstrap 5 só possui `alert-danger`, não `alert-error`.
- **Impacto:** erros importantes (login bloqueado, permissão negada, validação de anexo) aparecem sem o destaque visual vermelho esperado, podendo passar despercebidos e prejudicando usuários que dependem de contraste/cor.
- **Sugestão:** mapear as tags no settings (`MESSAGE_TAGS = {messages.ERROR: 'danger'}`) ou traduzir no template; manter `success`, `warning` e `info` como estão.
- **Status:** ✅ Corrigido em `ad50051` (17/11/2026).

### G-03 — Baixa
- **Arquivo:linha:** `templates/base.html:135`, `templates/base.html:155`, `templates/base.html:169`, `templates/usuarios/lista_usuarios.html:45-50`, `templates/prontuarios/detalhe_prontuario.html:159` e `templates/pacientes/lista_pacientes.html:20`
- **Problema:** Vários controles dependem apenas de ícone, `title` ou placeholder: o botão que abre a sidebar não tem `aria-label`/`aria-expanded`, os botões de fechar alerta não têm rótulo, as ações de editar/redefinir senha e baixar/remover anexo são somente ícones, o input de arquivo não tem `<label>` associado e a busca de pacientes não tem label visível.
- **Impacto:** usuários de leitor de tela e navegação por teclado não conseguem identificar a finalidade dos controles; o placeholder desaparece ao digitar e não substitui um rótulo acessível.
- **Sugestão:** adicionar `aria-label`/texto visualmente oculto nos botões de ícone, `aria-expanded` e `aria-controls` no toggle da sidebar, `<label for>` nos campos (inclusive upload e busca) e manter o placeholder apenas como dica adicional.
- **Status:** ✅ Corrigido em `a14f791` (17/11/2026).

## Lote 9 — templates: pacientes e prontuários

### R-07 — Baixa
- **Arquivo:linha:** `templates/prontuarios/relatorios.html:7` e `prontuarios/views_relatorios.py:28`
- **Problema:** O formulário de relatórios usa `GET`, então o ID do paciente, o período e os profissionais selecionados vão na query string da URL.
- **Impacto:** dados clínicos indiretos (quem foi atendido e em que período) ficam registrados no histórico do navegador, em logs de proxy/servidor e em qualquer link compartilhado; a geração também pode ser disparada por prefetch ou navegação de terceiros.
- **Sugestão:** enviar o formulário por `POST` com CSRF (a resposta continua sendo o arquivo), manter `Cache-Control: private, no-store` e evitar registrar a query string dessa rota nos logs de acesso.
- **Status:** ✅ Corrigido em `ad50051` (17/11/2026).

## Lote 10 — templates: financeiro, parceiros e auditoria

### F-05 — Baixa
- **Arquivo:linha:** `templates/financeiro/detalhe_projeto.html:105` e `templates/financeiro/detalhe_projeto.html:130`
- **Problema:** Os botões “Nova” de contribuição e despesa dentro do projeto apontam para os formulários sem informar o projeto, e as views `criar_contribuicao`/`criar_despesa` não leem um projeto inicial da query string.
- **Impacto:** o usuário que parte do detalhe do projeto precisa escolher o projeto novamente; se esquecer, o lançamento é salvo como “Sem projeto” ou associado ao projeto errado, distorcendo os totais por projeto.
- **Sugestão:** acrescentar `?projeto={{ projeto.pk }}` nos links e inicializar o campo `projeto` do formulário a partir de `request.GET` (validando que o projeto existe e está ativo), mantendo a possibilidade de alterar.
- **Status:** ✅ Corrigido em `ad50051` (17/11/2026).

Sem achados novos nos demais templates de financeiro, parceiros e auditoria além dos já registrados em F-03, PA-03 e AU-05 e do G-01 (paginação sem filtros).

## Resumo final

Revisão estática concluída sem alteração de código. Contagem original: **1 alta, 12 médias e 33 baixas — 46 achados no total**. **Status em 17/11/2026: 46 de 46 corrigidos** (mapa por commit no topo).

### Alta prioridade (1)

- **U-01 — Alta:** qualquer perfil `admin` pode redefinir a senha de contas `master`/superusuário, permitindo escalada vertical até o Django admin. É o achado mais crítico e deve ser corrigido antes de qualquer implantação.

### Média prioridade (12)

- **U-02:** criação, edição, desativação e redefinição de senha de usuários sem auditoria.
- **P-01:** admin de pacientes ignora validações de CPF/data e grava CPF vazio como string, quebrando a unicidade.
- **P-02:** cadastro, edição, arquivamento e reativação de pacientes sem auditoria.
- **R-01:** relatório clínico omite a queixa principal da consulta.
- **R-02:** `KeepTogether` em cada registro pode estourar a página e derrubar a geração do PDF.
- **F-01:** lançamentos e cancelamentos financeiros sem trilha de auditoria.
- **F-02:** contribuições/despesas canceladas continuam editáveis e podem ser reabertas silenciosamente.
- **PA-01:** admin de parceiros valida unicidade antes de normalizar o CPF/CNPJ, podendo gerar `IntegrityError`.
- **PA-02:** criação, edição e desativação de parceiros sem auditoria.
- **C-01:** `/admin/` é uma segunda porta de login sem bloqueio progressivo e sem registro em `LogAuditoria`.
- **C-02:** usuário/senha/nome do banco em `DATABASE_URL` não são decodificados com `unquote`.
- **C-03:** o primeiro IP de `X-Forwarded-For` é tratado como confiável, permitindo spoofing quando o proxy apenas anexa o cabeçalho.

### Baixa prioridade (33)

- **Usuários e acesso (10):** U-03 a U-09, C-04 a C-06.
- **Pacientes (6):** P-03 a P-08.
- **Prontuários (5):** R-03 a R-07.
- **Financeiro (3):** F-03 a F-05.
- **Parceiros (1):** PA-03.
- **Auditoria (5):** AU-01 a AU-05.
- **Templates/UI (3):** G-01 a G-03.

Os itens baixos concentram-se em: validação e normalização de dados, uso de `date.today()` em vez de `timezone.localdate()`, imutabilidade apenas em Python, paginação/consultas sem limite, imutabilidade contornável da auditoria, validação silenciosa de configuração de acesso, HSTS agressivo por padrão, fallback silencioso para SQLite, filtros de paginação perdidos, classes de alerta incompatíveis com Bootstrap e acessibilidade dos controles.

### Ordem sugerida de correção (executada)

> A ordem abaixo foi a sugestão original da revisão. A execução seguiu as 5 ondas do
> plano `docs/plans/2026-11-17-correcoes-pendentes.md`; todos os itens estão corrigidos.

1. **U-01** — impedir que `admin` redefina senha de `master`/superusuário e auditar a ação.
2. **U-02, P-02, F-01 e PA-02** — fechar as lacunas de auditoria em usuários, pacientes, financeiro e parceiros.
3. **R-01 e R-02** — corrigir o conteúdo e a robustez da geração de relatórios clínicos.
4. **C-01 e C-03** — proteger o login do admin e corrigir a leitura de `X-Forwarded-For`.
5. **C-02, C-04 e C-05** — endurecer o deploy (decodificação da URL do banco, HSTS coerente com TLS e exigência de banco explícito).
6. **F-02 e F-04** — bloquear edição de cancelados e garantir valores positivos no banco.
7. **G-01, G-02, F-05 e R-07** — corrigir paginação com filtros, alertas de erro, pré-seleção de projeto e exposição de filtros clínicos via GET.
