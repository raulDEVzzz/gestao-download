# Métricas de SQA — DownLoAd - Sistema de Gestão

**Data da execução:** 04/11/2026  
**Projeto:** `gestao-download-v1`  
**Ambiente:** `.venv-sqa` — Python 3.15.2, Django 5.2.18  
**Escopo:** testes automatizados, cobertura, verificação de deploy, análise estática de segurança, lint, auditoria de dependências e contagem de artefatos.  
**Integridade:** nenhum arquivo de código, `.env` ou banco de dados foi alterado. Apenas o ambiente `.venv-sqa` e este relatório foram criados.

---

## Números principais

| Indicador | Resultado |
|---|---:|
| Testes executados | **253** |
| Testes aprovados | **253 (100%)** |
| Testes falhos / erros | **0** |
| Tempo da suíte de testes | **31,41 s** |
| Cobertura total (relatório padrão) | **96,8%** |
| Cobertura do código da aplicação (sem arquivos de teste) | **93,9%** |
| `manage.py check --deploy` | **6 warnings, 0 errors** |
| Bandit | **21 achados: 0 High, 0 Medium, 21 Low** |
| Ruff | **216 erros de lint** (160 fora de migrations) |
| pip-audit | **0 vulnerabilidades conhecidas** |
| Apps Django de negócio | **6** |
| Modelos | **13 classes** |
| Views | **57 funções** |
| Rotas URL | **62 padrões** |
| Templates | **35 arquivos HTML** |
| Arquivos de teste | **17** |

---

## Resumo das ferramentas

| Ferramenta | Comando resumido | Resultado | Exit | Achados por severidade |
|---|---|---|---:|---|
| Testes Django | `python manage.py test` | 253 testes, todos aprovados, 31,41 s | 0 | 0 falhas |
| Cobertura | `coverage run manage.py test` + `coverage report -m` | 96,8% total; 93,9% sem testes | 0 | 168 statements não cobertos (167 sem testes) |
| Django deploy | `python manage.py check --deploy` | 6 warnings, 0 errors | 0 | 6 warnings de segurança |
| Bandit | `bandit -r .` com exclusões | 21 achados | 1 (achados) | **0 High / 0 Medium / 21 Low** |
| Ruff | `ruff check .` com exclusão de ambientes | 216 erros | 1 (achados) | Sem classificação por severidade; 160 fora de migrations |
| pip-audit | `pip-audit` e `pip-audit -r requirements.txt` | Nenhuma vulnerabilidade conhecida | 0 | 0 |

> Bandit e Ruff retornaram código 1 por encontrarem achados, não por falha de execução.

---

## 1. Testes automatizados

**Comando:**

```powershell
.\.venv-sqa\Scripts\python.exe manage.py test
```

**Saída principal:**

```text
Found 253 test(s).
System check identified no issues (0 silenced).
.......................................................................................................................
.......................................................................................................................
...............
----------------------------------------------------------------------
Ran 253 tests in 31.407s

OK
```

**Resultado:** 253 testes executados, 253 aprovados, 0 falhas, 0 erros e 0 skips. Tempo reportado pelo Django: **31,407 s**; tempo total do comando: **32,79 s**.

---

## 2. Cobertura de código

**Comandos:**

```powershell
$env:COVERAGE_FILE="$env:TEMP\opencode\sqa\.coverage"
.\.venv-sqa\Scripts\coverage.exe run manage.py test
.\.venv-sqa\Scripts\coverage.exe report -m
```

**Resultado do relatório padrão:** `TOTAL 5246 statements, 168 miss, 96,8%`.

A métrica é de **cobertura de linha/statements**; branch coverage não foi habilitado. A coluna “sem testes” recalcula a cobertura excluindo `tests.py` e `test_*.py` do numerador e do denominador. É a leitura mais representativa da cobertura do código de produção.

| App / módulo | Statements (com testes) | Cobertura com testes | Cobertura sem testes |
|---|---:|---:|---:|
| auditoria | 468 | 99,4% | 97,6% |
| core | 209 | 89,0% | 87,3% |
| financeiro | 695 | 96,0% | 93,0% |
| pacientes | 1.124 | 96,5% | 93,6% |
| parceiros | 307 | 96,7% | 94,8% |
| prontuarios | 1.503 | 98,1% | 96,4% |
| usuarios | 929 | 96,2% | 92,9% |
| `manage.py` (raiz) | 11 | 81,8% | 81,8% |
| **Total** | **5.246** | **96,8%** | **93,9%** |

**Leitura:** a suíte cobre bem todas as apps. O menor índice está em `core` (87,3% sem testes), influenciado principalmente por ramos de configuração em `core/settings.py`. Entre as apps de negócio, `usuarios` (92,9%), `financeiro` (93,0%) e `pacientes` (93,6%) são as que mais se beneficiariam de testes adicionais.

---

## 3. Verificação de deploy

**Comando:**

```powershell
.\.venv-sqa\Scripts\python.exe manage.py check --deploy
```

**Resultado:** `System check identified 6 issues (0 silenced)` — **6 warnings, 0 errors**, exit code 0.

| Código | Achado |
|---|---|
| `security.W004` | `SECURE_HSTS_SECONDS` não configurado |
| `security.W008` | `SECURE_SSL_REDIRECT` não está como `True` |
| `security.W009` | `SECRET_KEY` fraca/curta ou com prefixo `django-insecure-` |
| `security.W012` | `SESSION_COOKIE_SECURE` não está como `True` |
| `security.W016` | `CSRF_COOKIE_SECURE` não está como `True` |
| `security.W018` | `DEBUG=True` |

**Contexto:** os avisos refletem o `.env` de desenvolvimento atual (`DEBUG=True`). O próprio `core/settings.py` impede `SECRET_KEY` fraca quando `DEBUG=False`, mas os demais ajustes de HTTPS/HSTS/cookies ainda precisam ser verificados no ambiente real de produção.

---

## 4. Bandit — análise estática de segurança

**Comando:**

```powershell
.\.venv-sqa\Scripts\bandit.exe -r . `
  -x "*venv*,*backups*,*scratch*,*tmp*,*migrations*,*.git*" `
  -f json -o "$env:TEMP\opencode\sqa\bandit.json"
```

**Escopo:** 86 arquivos Python, **6.989 linhas de código**, excluindo ambientes virtuais, migrations, backups, `scratch` e `tmp`. Nenhum `#nosec` foi usado.

**Resultado:** **21 achados, todos Low** — 0 High, 0 Medium. Confiança: 17 Medium e 4 High.

| Regra | Qtde | Severidade | Onde / observação |
|---|---:|---|---|
| `B106` | 10 | Low | Senhas literais em chamadas de teste (`create_user`, `create_superuser`) |
| `B105` | 7 | Low | Strings de senha em arquivos de teste |
| `B110` | 2 | Low | `try/except/pass` em `prontuarios/relatorios.py:123` e `:278` |
| `B406` | 1 | Low | Uso de `xml.sax.saxutils.escape` em `prontuarios/relatorios.py:3` |
| `B112` | 1 | Low | `try/except/continue` em `prontuarios/test_relatorios.py:27` |

**Achados em código de produção (3):**

- `prontuarios/relatorios.py:3` — `B406` (Low): uso de `escape` do módulo XML; tende a ser falso positivo, pois é escape de saída, não parsing de entrada não confiável.
- `prontuarios/relatorios.py:123` — `B110` (Low): `except Exception: pass` ao inserir imagem/logo no relatório.
- `prontuarios/relatorios.py:278` — `B110` (Low): `except Exception: pass` ao inserir logo em célula de tabela.

Os outros 18 achados estão em arquivos de teste e correspondem a credenciais fixas de fixtures, prática comum em testes, mas que pode ser padronizada com constantes ou fábricas.

---

## 5. Ruff — lint e qualidade de código

**Comando:**

```powershell
.\.venv-sqa\Scripts\ruff.exe check . `
  --exclude ".venv,.venv-novo,.venv-sqa,backups,scratch,tmp"
```

**Resultado:** **216 erros**, exit code 1. O comando inclui migrations; fora delas são **160 erros**.

| Regra | Qtde | Observação |
|---|---:|---|
| `RUF012` | 143 | Atributos mutáveis de classe; 93 fora de migrations. Predominante em `models.py`, `admin.py` e `forms.py`; em Django, grande parte é idiomática e não representa defeito em tempo de execução. |
| `I001` | 40 | Blocos de import fora de ordem |
| `C408` | 14 | Uso desnecessário de `dict()` no lugar de literal |
| `BLE001` | 7 | `except Exception` amplo |
| `SIM117` | 3 | `with` aninhado que pode ser combinado |
| `F401` | 3 | Import não utilizado |
| `S110` | 2 | `try/except/pass` |
| `SIM905` | 1 | String estática com `split` |
| `S112` | 1 | `try/except/continue` |
| `FURB167` | 1 | Uso de `re.S` no lugar de `re.DOTALL` |
| `F841` | 1 | Variável local atribuída e não usada |
| **Total** | **216** | **56 em migrations; 160 no código da aplicação; 46 correções automáticas disponíveis (14 unsafe)** |

**Arquivos com mais achados:** `financeiro/admin.py` (13), `financeiro/models.py` (11), `pacientes/models.py` (10), `usuarios/admin.py` (10), `prontuarios/relatorios.py` (7).

**Leitura:** Ruff não possui modelo de severidade. A maior parte é higiene de estilo (`RUF012`, `I001`, `C408`). Os pontos com maior valor de correção são `F401`, `F841`, `BLE001`, `S110` e `S112`, que indicam imports/variáveis sem uso e tratamento de exceções amplo demais.

---

## 6. pip-audit — vulnerabilidades em dependências

**Comandos:**

```powershell
.\.venv-sqa\Scripts\pip-audit.exe
.\.venv-sqa\Scripts\pip-audit.exe -r requirements.txt
```

**Resultado:**

- Ambiente `.venv-sqa`: **No known vulnerabilities found** (exit 0).
- Dependências declaradas em `requirements.txt`: **No known vulnerabilities found** (exit 0).

**Dependências principais auditadas:** Django 5.2.18, psycopg2-binary 2.9.13, python-dotenv 1.2.4, Pillow 13.0.0, reportlab 5.1.0, python-docx 1.2.0. Ferramentas: coverage 7.17.2, bandit 1.9.4, ruff 0.17.3, pip-audit 2.10.1.

O `pip-audit -r requirements.txt` emitiu apenas um aviso operacional sobre caminho curto de diretório temporário no Windows (`ADMINI~1`), sem relação com vulnerabilidades.

---

## 7. Contagem de artefatos

**Critérios:**

- **Apps:** diretórios com `apps.py` registrados em `INSTALLED_APPS`; `core` é o pacote de configuração e não foi contado como app de negócio.
- **Modelos:** classes declaradas em `*/models.py` (inclui `Usuario`, que estende `AbstractUser`).
- **Views:** funções públicas em `*/views*.py`, excluindo helpers com prefixo `_`.
- **Rotas:** chamadas `path()`/`re_path()` nos `urls.py`.
- **Templates:** arquivos `.html` em `templates/`.
- **Arquivos de teste:** `tests.py` e `test_*.py` nas apps e em `core`.
- **Arquivos Python:** `.py` fora de ambientes virtuais, backups, `scratch` e `tmp`.

| App | Modelos | Views | Arquivos de teste | Statements | Cobertura com testes | Cobertura sem testes |
|---|---:|---:|---:|---:|---:|---:|
| auditoria | 1 | 1 | 1 | 468 | 99,4% | 97,6% |
| core | 0 | 0 | 1 | 209 | 89,0% | 87,3% |
| financeiro | 3 | 16 | 1 | 695 | 96,0% | 93,0% |
| pacientes | 3 | 17 | 4 | 1.124 | 96,5% | 93,6% |
| parceiros | 1 | 5 | 1 | 307 | 96,7% | 94,8% |
| prontuarios | 3 | 9 | 6 | 1.503 | 98,1% | 96,4% |
| usuarios | 2 | 9 | 3 | 929 | 96,2% | 92,9% |
| `manage.py` | — | — | — | 11 | 81,8% | 81,8% |
| **Total** | **13** | **57** | **17** | **5.246** | **96,8%** | **93,9%** |

**Complementos:**

- **62 rotas URL** distribuidas em 7 arquivos `urls.py`.
- **35 templates HTML**, todos em `templates/` na raiz do projeto; não há templates `.html` nas apps.
- **117 arquivos Python** no projeto (incluindo migrations e `manage.py`).
- **6.989 linhas de código** contadas pelo Bandit no escopo de análise (excluindo migrations e diretórios gerados).

---

## 8. Ocorrências durante a execução

1. **`.venv` e `.venv-novo` inutilizáveis.** Os dois ambientes apontam para interpretadores inexistentes (`C:\Users\Paulo\...` e `C:\Users\raul\...`). Foi criado um ambiente novo em `.venv-sqa` com o Python 3.15.2 instalado na máquina.
2. **Falha inicial ao instalar o Bandit.** O `pip install` conjunto falhou ao compilar `PyYAML 6.0.3` porque não há wheel `cp315` para Windows e o Microsoft Visual C++ Build Tools não está instalado. Contorno: instalar primeiro o `requirements.txt`, depois o PyYAML em modo Python puro com `PYYAML_FORCE_LIBYAML=0` e, por fim, o Bandit. O Bandit 1.9.4 funcionou normalmente; o contorno não altera os resultados da análise.
3. **Bandit com exclusões no Windows.** A primeira execução com padrões simples não excluiu `tmp/review-deps` e os ambientes virtuais, gerando milhares de falsos achados de bibliotecas de terceiros. A execução válida usou globs recursivos (`*venv*`, `*migrations*`, etc.) e varreu 86 arquivos do projeto.
4. **Ruff inclui migrations.** O comando solicitado (`ruff check .`) foi executado sem excluir migrations; por isso o total de 216 inclui 56 achados em migrations. O relatório também apresenta o recorte de 160 achados no código da aplicação.
5. **Versão do Python.** O README declara 3.11.9 como versão testada; esta execução usou Python 3.15.2, o único interpretador disponível na máquina. A suíte passou integralmente, mas diferenças de runtime entre versões podem existir.

---

## 9. Integridade do projeto

- `.env` — SHA-256 antes e depois: `2630F6D6BC9312C8417184D1F68AD02C6B4AEE2A51732F2F8E87DC9763CE3DBC`
- `db.sqlite3` — SHA-256 antes e depois: `39283FDDB9521E4E01CDAA34F8461134E536444959AD6F03709866B0BFE8B42F`
- O `.coverage` existente não foi sobrescrito; os dados de cobertura foram gravados em `%TEMP%\opencode\sqa\.coverage`.
- O banco de testes do Django foi criado e destruído automaticamente; o `db.sqlite3` de desenvolvimento não foi tocado.
- Nenhum arquivo de código-fonte foi editado.

---

## 10. Leitura para o plano de SQA

**Pontos fortes da linha de base:**

- Suíte verde: **253/253 testes** em aproximadamente 31 s.
- Cobertura de código de aplicação em **93,9%**, com todas as apps acima de 92,9% (exceto `core`, que é configuração).
- **Nenhuma vulnerabilidade conhecida** nas dependências declaradas nem no ambiente auditado.
- Bandit sem achados Medium ou High.

**Prioridades sugeridas:**

1. **Produção:** eliminar os 6 warnings de `check --deploy` no ambiente real (`DEBUG=False`, `SECRET_KEY` forte, `ALLOWED_HOSTS`, redirecionamento HTTPS, cookies seguros e HSTS).
2. **Cobertura:** estabelecer piso de 95% para código de aplicação e focar `core` (87,3%), `usuarios` (92,9%), `financeiro` (93,0%) e `pacientes` (93,6%).
3. **Lint:** aplicar as 46 correções automáticas do Ruff, configurar exceções para migrations e para `RUF012` idiomático de Django e corrigir `F401`, `F841`, `BLE001`, `S110` e `S112`.
4. **Segurança:** revisar os 3 achados Low de produção em `prontuarios/relatorios.py`; manter Bandit sem Medium/High como critério de aceitação.
5. **CI:** executar testes, cobertura, `check --deploy`, Bandit, Ruff e `pip-audit` a cada alteração, com `pip-audit` também em agenda periódica.

**Resumo executivo:** o projeto tem uma base de testes e cobertura forte. As lacunas principais são de **configuração de produção**, **higiene de lint** e **tratamento de exceções em relatórios**, não de falhas funcionais ou vulnerabilidades conhecidas nas dependências.
