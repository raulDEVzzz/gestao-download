# Estado atual do sistema DownLoAd

Este documento resume o que o sistema já faz hoje e as decisões que ainda dependem da ONG. Ele descreve apenas funções que existem no sistema, sem prometer recursos futuros.

## O que o sistema já faz

### Pacientes

- Cadastro e edição de pacientes pela administração, com dados pessoais, responsável, contatos, endereço, CEP e foto.
- CPF opcional, com conferência dos dígitos e impedimento de cadastro repetido.
- Busca por nome, CPF, nome do responsável ou data de nascimento.
- Separação entre pacientes ativos e arquivados. Arquivar não apaga o histórico, e o paciente pode ser reativado.
- Lista de "Meus Pacientes" para cada profissional, com apenas os acompanhamentos aprovados.
- Diretório "Todos os Pacientes" para o profissional consultar a identificação básica e pedir vínculo. O cadastro completo e o prontuário só são liberados depois que a administração aprova o pedido.
- Foto do paciente protegida: só é exibida para quem tem permissão sobre aquele paciente.

### Prontuário e anexos

- Registro de atendimentos por profissionais vinculados ao paciente, com tipo de consulta, data, queixa, evolução geral, evolução física, cognitiva e comportamental, conduta, próxima consulta e observações.
- Histórico dos atendimentos da equipe para o mesmo paciente.
- Cada profissional edita apenas os próprios registros; a administração também pode editar.
- Toda criação, edição, envio ou remoção de anexo gera uma versão com autor, data, motivo e dados anteriores.
- Anexos em PDF, imagens, DOCX e ODT, com limite de 10 MB. Ficam em área privada, com download registrado e remoção sem apagar o histórico.
- Paciente arquivado não recebe novos atendimentos até ser reativado.

### Relatórios

- Geração de relatório por paciente em PDF ou Word (DOCX).
- Filtros por período e por profissionais.
- Acesso apenas para administração e profissionais com permissão sobre o paciente.
- Cada relatório gerado fica registrado na auditoria.

### Aniversários

- Painel com os aniversários dos próximos 7 dias.
- Página com opção de 7 ou 30 dias.
- Link que abre o WhatsApp com uma mensagem de parabéns já preenchida, quando há telefone válido.
- Registro manual de que o lembrete foi enviado, uma vez por paciente por ano. O sistema não envia mensagens sozinho.

### Parceiros

- Cadastro de empresas, institutos, pessoas, órgãos de governo e outros parceiros.
- Dados de contato, CPF/CNPJ com validação, endereço, site, forma de ajuda e observações.
- Busca e filtros por tipo e situação (ativo ou inativo).
- Histórico das contribuições recebidas de cada parceiro.

### Financeiro

- Cadastro de projetos, com período, orçamento previsto, situação e parceiros envolvidos.
- Registro de contribuições, com doador cadastrado ou nome avulso, projeto, valor, data, forma de pagamento e situação.
- Registro de despesas, com categoria, fornecedor, projeto, valor, data, forma de pagamento e situação.
- Painel com valores recebidos, pagos e saldo, com filtros por período e por projeto.
- Contribuições e despesas canceladas em vez de apagadas, preservando o histórico.

### Usuários e segurança

- Perfis de master, administrador, profissional de saúde e recepcionista.
- Login, logout, troca de senha e redefinição de senha pela administração.
- Criação e edição de usuários pela administração, com possibilidade de desativar o acesso.
- Proteção para não deixar o sistema sem nenhum administrador ativo.
- Exigência de senha forte e opção de obrigar a troca no próximo acesso.
- Sessão encerrada por inatividade, com padrão de 30 minutos.
- Bloqueio temporário após várias tentativas de login erradas.
- Restrição opcional de horário e de rede para profissionais e recepção. Quando ativada, funciona de segunda a sexta, dentro do horário configurado; profissionais também precisam estar em uma rede autorizada. A administração não é restringida.

### Auditoria

- Registro que não pode ser alterado nem apagado de: visualização de prontuário, geração de relatório, download de anexo, pedido, aprovação e recusa de vínculo, login com sucesso, falha de login e logout.
- Consulta dos registros apenas pela administração, com filtros por usuário, ação, paciente e período.

### O que o sistema ainda não faz

- Não possui backup automático.
- Não possui autenticação em dois fatores.
- Não possui integração com Google Forms.
- Não possui área para pacientes ou familiares consultarem informações.
- Não possui controle de consentimento LGPD dentro do sistema.
- Não envia WhatsApp automaticamente; apenas prepara a mensagem para envio manual.
- Não possui agenda de atendimentos, controle de presença ou cobrança online.

## Quem acessa o quê

| Perfil | Acesso |
|---|---|
| Master e administrador | Tudo: pacientes, prontuários, relatórios, aniversários, parceiros, financeiro, usuários e auditoria. |
| Profissional de saúde | Painel, seus pacientes vinculados, diretório para pedir novos vínculos, prontuários dos pacientes vinculados e relatórios desses pacientes. Não acessa parceiros, financeiro, usuários nem auditoria. Pode ter restrição de horário e de rede. |
| Recepcionista | Painel, dados administrativos de todos os pacientes e aniversários. Não vê prontuários, relatórios, parceiros, financeiro, usuários nem auditoria. Não cadastra nem edita pacientes. Pode ter restrição de horário. |

Todos os perfis podem ver o próprio perfil e trocar a própria senha.

## Decisões que dependem da ONG

### Onde hospedar

O sistema pode ficar em um computador/servidor dentro da ONG ou em um serviço de hospedagem na internet. A escolha muda o custo, a disponibilidade e a forma de proteger o acesso. Se a ONG quiser usar a restrição por rede local para profissionais, o servidor precisa estar na rede da ONG ou acesso por VPN.

### Backup automático

Hoje não existe rotina automática de backup. A ONG precisa definir com que frequência o banco e os arquivos privados serão copiados, onde as cópias ficarão guardadas, quem será responsável e como será feito o teste de restauração.

### Uso do Google Forms

O sistema não se comunica com o Google Forms. A ONG precisa decidir se continua usando formulários externos, quem consolida as respostas e como os dados passam para o sistema, evitando duplicidade e acesso indevido.

### Política de privacidade e consentimento LGPD

O sistema guarda dados pessoais e dados de saúde. A ONG precisa definir o texto da política de privacidade, como o consentimento será coletado e registrado, por quanto tempo os dados serão guardados e quem responderá pelos pedidos de acesso, correção ou exclusão.

### Horário e rede para profissionais

A restrição de horário e rede existe, mas vem desligada. A ONG precisa decidir se vai usá-la, qual será o horário permitido e quais redes serão autorizadas, considerando o trabalho remoto e o acesso por celular.

### Autenticação em dois fatores

A autenticação em dois fatores ainda não está implementada. A ONG precisa decidir se esse nível extra de proteção será exigido, especialmente para administradores e para quem acessa prontuários.

### Dados oficiais da entidade

A ONG precisa confirmar o nome oficial, CNPJ, endereço, telefone, e-mail e logo que aparecerão nos relatórios e nas mensagens de aniversário. Esses dados são configurados no sistema e podem estar vazios ou com valores de exemplo.

### Uso do preenchimento automático de CEP

A busca automática de endereço pelo ViaCEP vem desligada. Se for ativada, o CEP digitado será enviado a um serviço externo. A ONG precisa decidir se aceita essa consulta externa ou se mantém o preenchimento manual.
