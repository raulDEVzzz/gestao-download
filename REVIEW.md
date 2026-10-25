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