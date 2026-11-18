# Entrega parcial — 5 de outubro de 2026

Protótipo funcional de acompanhamento clínico da Associação DownLoAd.
O percentual depende do critério do professor; esta entrega demonstra o fluxo central dos requisitos, sem prometer prontidão para uso real.

## Executar o projeto

Use o projeto normal e os dados fictícios já existentes. No PowerShell, na pasta do projeto:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Abra http://127.0.0.1:8000 e mantenha o terminal aberto. Ctrl+C encerra o servidor.
Use contas com senhas individuais. Para o roteiro, tenha uma conta de administrador, uma de recepção e duas de profissionais; se faltar alguma, cadastre-a pelo administrador em Usuários. Depois de carregar os dados fictícios, defina uma senha única para cada conta com `python manage.py changepassword <usuario>`. O banco SQLite já existente não foi alterado; redefina suas senhas antes de compartilhar o ambiente e não use dados reais nesse banco.
O administrador pode autorizar profissionais no cadastro. Um profissional sem vínculo pode solicitar acompanhamento em Todos os Pacientes; o paciente e seu histórico só ficam acessíveis depois da aprovação administrativa. A lista Meus Pacientes reúne os vínculos aprovados.
As alterações do ensaio ficam salvas no banco normal do projeto.

## Roteiro de 7 a 10 minutos

1. Explique o problema: registros fragmentados entre profissionais e necessidade de acompanhar a evolução em um local comum.
2. Entre como administrador. Mostre a busca e os pacientes fictícios já cadastrados.
3. Cadastre um novo paciente fictício. Informe os dados obrigatórios, CEP `01001-000`, aguarde o preenchimento e acrescente o número. A consulta depende de internet; se indisponível, preencha os campos manualmente.
4. No cadastro, selecione fisioterapeuta autorizado e fonoaudiólogo autorizado em Profissionais autorizados. Salve e mostre os dados do paciente.
5. Saia e entre como fisioterapeuta autorizado. Abra o paciente e registre um atendimento com evolução e conduta. Mostre o histórico com data e autoria.
6. Saia e entre como fonoaudiólogo autorizado. Consulte o registro do fisioterapeuta e mostre que o botão de edição não aparece. Registre um atendimento da outra área.
7. Entre como recepcionista. Mostre o cadastro administrativo, o cadastro de novo paciente, as solicitações de vínculo, os parceiros, o financeiro e o menu de relatórios. Confirme que ela continua sem acesso a prontuários, usuários e auditoria, inclusive por URL direta.
8. Entre como um profissional sem vínculo. Mostre Meus Pacientes vazio e solicite acompanhamento em Todos os Pacientes. Antes da aprovação, o cadastro e o histórico não ficam acessíveis. Entre como administrador, aprove a solicitação e confirme que o profissional passa a ver o paciente; registros de outros autores continuam sem permissão de edição.
9. Volte a administrador, arquive um paciente e use o filtro Arquivados na lista. Abra o cadastro, mostre o histórico preservado e reative o paciente.
10. Feche com a tabela de requisitos e o planejamento: versões do prontuário, backup e preparação para produção.

## Requisitos funcionais e evidências

| Requisito | Situação da entrega | Evidência para apresentar |
|---|---|---|
| RF01 — usuários e perfis | Implementado no protótipo | Cadastro de usuários por administrador; perfis de administrador, master, profissional e recepção |
| RF02 — autenticação | Implementado no protótipo | Login, logout e bloqueio de usuário desativado |
| RF03 — cadastro de pacientes | Implementado no protótipo | Dados pessoais, responsável e endereço separado |
| RF04 — profissionais | Implementado no protótipo | Perfil profissional, especialidade e registro |
| RF05 — prontuário eletrônico | Implementado no protótipo | Avaliação, evolução, conduta e observações |
| RF06 — evolução periódica | Parcial; validar com a entidade | Registros sucessivos com evolução geral, física, cognitiva e comportamental; validar os indicadores com a entidade |
| RF07 — compartilhamento autorizado | Implementado no protótipo | Profissionais podem se vincular pelo diretório e consultar registros da equipe |
| RF08 — atualização cadastral | Implementado no protótipo | Edição de paciente e de profissional pelo perfil permitido |
| RF09 — pesquisa | Implementado no protótipo | Busca por nome, CPF, responsável e nascimento; filtro ativos/arquivados |
| RF10 — relatórios | Implementado no protótipo | Exportação em PDF e Word (DOCX) por paciente atendido, com seleção de profissionais, filtro de período e acesso limitado à equipe autorizada |
| RF11 — histórico cronológico | Parcial | Histórico ordenado e preservado no arquivamento; falta guardar versões das edições |

## Requisitos não funcionais

| Requisito | Evidência ou pendência |
|---|---|
| RNF01 — controle de acesso | Regras por perfil e paciente, verificadas por testes; configuração de produção pendente |
| RNF02 — sigilo | Recepção sem dados clínicos; acesso limitado à equipe; validação operacional pendente |
| RNF03 — usabilidade | Formulários e navegação presentes; validar com usuários da ONG |
| RNF04 — desempenho | Não avaliado com carga representativa |
| RNF05 — integridade | Validações e proteção contra exclusão de histórico; versões de registros pendentes |
| RNF06 — manutenção | Aplicações separadas, migrações e testes; documentação operacional a ampliar |
| RNF07 — compatibilidade | Testar no navegador e computador da apresentação e da ONG |
| RNF08 — backup | Backup automático e teste de restauração pendentes |
| RNF09 — disponibilidade | Sem implantação e monitoramento de operação |
| RNF10 — crescimento | Arquitetura inicial; crescimento não validado por testes de carga |

## Ensaio e reserva

- Execute o roteiro completo antes da apresentação, incluindo salvar, sair e entrar com outro perfil.
- Atualize a página com Ctrl+F5 se houver JavaScript antigo em cache.
- Use somente os pacientes fictícios já existentes no projeto.
- Capture manualmente as telas de cadastro, prontuário, compartilhamento e arquivamento após o ensaio para ter uma reserva.
- Confira acesso à internet para o CEP; o cadastro funciona com preenchimento manual.
- Não declare produção concluída: auditoria de alterações, backup automático e HTTPS estão pendentes.

## Verificações automatizadas

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

Os testes incluem cadastro, busca, registro compartilhado, restrições por perfil e vínculo, sessão desativada, endereço, arquivamento e reativação. Eles não substituem o ensaio visual no navegador.

## Integração da versão do colega

Foram integrados relatórios em PDF e Word, evoluções física/cognitiva/comportamental, busca por nascimento, CPF único opcional e perfil master. O master tem as mesmas permissões administrativas do administrador neste protótipo. Mantidos endereço com CEP e complemento, interface, validações, arquivamento e acesso por equipe. Login valida o destino de retorno e logout usa POST.

Backup anterior à integração: `backups/antes_integracao_20261003_221451` (código e banco). Migrações aplicadas; 34 testes aprovados. Preservados 16 pacientes, 47 prontuários, 7 usuários e 34 vínculos.

## Seleção de pacientes pelo profissional

No menu profissional, Meus Pacientes reúne apenas seus pacientes vinculados. Todos os Pacientes permite pesquisar e solicitar acompanhamento; um administrador precisa aprovar o vínculo. O diretório mostra identificação básica; o cadastro completo, os prontuários e os relatórios ficam disponíveis após a aprovação. Pacientes arquivados não aceitam novas solicitações. O filtro Arquivados permanece disponível; novos atendimentos de pacientes arquivados continuam bloqueados até reativação.
