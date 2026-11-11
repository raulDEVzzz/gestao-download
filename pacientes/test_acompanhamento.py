from django.contrib.admin.sites import AdminSite
from django.test import TestCase, Client
from django.urls import reverse
from usuarios.models import Usuario
from prontuarios.models import Prontuario
from .admin import PacienteAdmin
from .forms import PacienteForm
from .models import Paciente, SolicitacaoVinculo


class AcompanhamentoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.profissional = Usuario.objects.create_user(username='profissional_lista', perfil='profissional')
        cls.colega = Usuario.objects.create_user(username='colega_lista', perfil='profissional')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_lista', perfil='recepcionista')
        cls.admin = Usuario.objects.create_user(username='admin_lista', perfil='admin')
        cls.paciente = Paciente.objects.create(nome='Paciente da equipe', data_nascimento='2012-01-01', sexo='M', diagnostico='DIAGNOSTICO_PRIVADO', telefone_responsavel='TELEFONE_PRIVADO')
        cls.paciente.profissionais.add(cls.colega)
        cls.registro = Prontuario.objects.create(paciente=cls.paciente, profissional=cls.colega, data_consulta='2026-01-01', evolucao='REGISTRO_PRIVADO')

    def test_listas_separadas_e_sem_clinico_antes_de_adicionar(self):
        self.client.force_login(self.profissional)
        todos = self.client.get(reverse('todos_pacientes'))
        self.assertContains(todos, self.paciente.nome)
        self.assertContains(todos, 'Solicitar acompanhamento')
        self.assertNotContains(todos, 'DIAGNOSTICO_PRIVADO')
        self.assertNotContains(todos, 'TELEFONE_PRIVADO')
        self.assertNotContains(self.client.get(reverse('lista_pacientes')), self.paciente.nome)
        self.assertEqual(self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk])).status_code, 404)

    def test_solicitacao_pendente_nao_libera_acesso_e_nao_duplica(self):
        self.client.force_login(self.profissional)
        url = reverse('adicionar_meu_paciente', args=[self.paciente.pk])
        for _ in range(2):
            self.assertRedirects(self.client.post(url), reverse('todos_pacientes'))
        self.assertFalse(self.paciente.profissionais.filter(pk=self.profissional.pk).exists())
        self.assertEqual(SolicitacaoVinculo.objects.filter(
            paciente=self.paciente, profissional=self.profissional,
            status=SolicitacaoVinculo.PENDENTE,
        ).count(), 1)
        self.assertNotContains(self.client.get(reverse('lista_pacientes')), self.paciente.nome)
        self.assertContains(self.client.get(reverse('todos_pacientes')), 'Solicitação pendente de aprovação')
        self.assertEqual(self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk])).status_code, 404)

    def test_aprovacao_libera_acompanhamento_e_preserva_equipe(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
        )
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse(
            'decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar'],
        ))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, SolicitacaoVinculo.APROVADA)
        self.assertEqual(solicitacao.decidido_por, self.admin)
        self.assertEqual(set(self.paciente.profissionais.all()), {self.profissional, self.colega})
        self.client.force_login(self.profissional)
        self.assertContains(self.client.get(reverse('lista_pacientes')), self.paciente.nome)
        self.assertContains(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])), 'REGISTRO_PRIVADO')
        self.assertEqual(self.client.post(reverse('criar_prontuario', args=[self.paciente.pk]), {'tipo_consulta': 'terapia', 'data_consulta': '2026-01-02', 'evolucao': 'Meu atendimento'}).status_code, 302)
        self.assertEqual(self.client.get(reverse('editar_prontuario', args=[self.registro.pk])).status_code, 403)

    def test_recusa_preserva_historico_e_permite_nova_solicitacao(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
        )
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse(
            'decidir_solicitacao_vinculo', args=[solicitacao.pk, 'recusar'],
        ))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, SolicitacaoVinculo.RECUSADA)
        self.client.force_login(self.profissional)
        self.client.post(reverse('adicionar_meu_paciente', args=[self.paciente.pk]))
        self.assertEqual(SolicitacaoVinculo.objects.filter(
            paciente=self.paciente, profissional=self.profissional,
        ).count(), 2)
        self.assertEqual(SolicitacaoVinculo.objects.filter(
            paciente=self.paciente, profissional=self.profissional,
            status=SolicitacaoVinculo.PENDENTE,
        ).count(), 1)

    def test_adicao_exige_post_login_perfil_ativo_e_csrf(self):
        url = reverse('adicionar_meu_paciente', args=[self.paciente.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        for usuario in [self.recepcao, self.admin]:
            self.client.force_login(usuario)
            self.assertEqual(self.client.post(url).status_code, 403)
            self.assertEqual(self.client.get(reverse('todos_pacientes')).status_code, 403)
        self.client.force_login(self.profissional)
        self.assertEqual(self.client.get(url).status_code, 405)
        seguro = Client(enforce_csrf_checks=True)
        seguro.force_login(self.profissional)
        self.assertEqual(seguro.post(url).status_code, 403)
        Usuario.objects.filter(pk=self.profissional.pk).update(ativo=False)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(self.paciente.profissionais.filter(pk=self.profissional.pk).exists())

    def test_recepcao_cadastra_mas_nao_edita_paciente(self):
        self.client.force_login(self.recepcao)
        dados = {
            'nome': 'Paciente da recepção',
            'data_nascimento': '2012-01-01',
            'sexo': 'F',
            'nome_responsavel': 'Responsável',
            'parentesco_responsavel': 'Mãe',
            'telefone_responsavel': '43999999999',
            'telefone': '43999999999',
        }
        resposta = self.client.get(reverse('criar_paciente'))
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, 'Informações de Saúde')
        resposta = self.client.post(reverse('criar_paciente'), dados)
        paciente = Paciente.objects.get(nome='Paciente da recepção')
        self.assertRedirects(resposta, reverse('detalhe_paciente', args=[paciente.pk]))

        self.assertEqual(self.client.get(reverse('editar_paciente', args=[self.paciente.pk])).status_code, 302)
        dados['nome'] = 'Paciente alterado indevidamente'
        self.assertEqual(self.client.post(reverse('editar_paciente', args=[self.paciente.pk]), dados).status_code, 302)
        self.paciente.refresh_from_db()
        self.assertEqual(self.paciente.nome, 'Paciente da equipe')

    def test_paciente_arquivado_nao_recebe_solicitacao_nem_aprovacao(self):
        Paciente.objects.filter(pk=self.paciente.pk).update(ativo=False)
        self.client.force_login(self.profissional)
        resposta = self.client.post(reverse('adicionar_meu_paciente', args=[self.paciente.pk]))
        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(SolicitacaoVinculo.objects.exists())

        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
        )
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse(
            'decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar'],
        ))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, SolicitacaoVinculo.PENDENTE)
        self.assertFalse(self.paciente.profissionais.filter(pk=self.profissional.pk).exists())

    def test_admin_e_formulario_nao_expoem_vinculo_direto(self):
        self.assertNotIn('profissionais', PacienteForm(user=self.admin).fields)
        admin = PacienteAdmin(Paciente, AdminSite())
        self.assertIn('profissionais', admin.exclude)
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('editar_paciente', args=[self.paciente.pk]))
        self.assertNotContains(resposta, 'Profissionais autorizados')
        self.assertNotContains(resposta, 'id_profissionais')

    def test_profissional_recebe_403_ao_decidir_solicitacao(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
        )
        self.client.force_login(self.profissional)
        for decisao in ['aprovar', 'recusar']:
            resposta = self.client.post(reverse(
                'decidir_solicitacao_vinculo', args=[solicitacao.pk, decisao],
            ))
            self.assertEqual(resposta.status_code, 403)
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, SolicitacaoVinculo.PENDENTE)
        self.assertFalse(self.paciente.profissionais.filter(pk=self.profissional.pk).exists())

    def test_recepcao_aprova_e_recusa_solicitacoes(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
        )
        self.client.force_login(self.recepcao)
        resposta = self.client.post(reverse(
            'decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar'],
        ))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, SolicitacaoVinculo.APROVADA)
        self.assertEqual(solicitacao.decidido_por, self.recepcao)
        self.assertTrue(self.paciente.profissionais.filter(pk=self.profissional.pk).exists())

        self.paciente.profissionais.remove(self.colega)
        outra = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.colega,
        )
        resposta = self.client.post(reverse(
            'decidir_solicitacao_vinculo', args=[outra.pk, 'recusar'],
        ))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        outra.refresh_from_db()
        self.assertEqual(outra.status, SolicitacaoVinculo.RECUSADA)
        self.assertEqual(outra.decidido_por, self.recepcao)
        self.assertFalse(self.paciente.profissionais.filter(pk=self.colega.pk).exists())

    def test_menu_da_recepcao_mostra_permissoes_de_leitura_e_gestao(self):
        self.client.force_login(self.recepcao)
        resposta = self.client.get(reverse('dashboard'))
        for nome in [
            'criar_paciente', 'solicitacoes_vinculo', 'relatorios_prontuarios',
            'lista_prontuarios', 'lista_parceiros', 'dashboard_financeiro',
        ]:
            self.assertContains(resposta, reverse(nome))
        html = resposta.content.decode()
        for caminho in ['/usuarios/', '/auditoria/']:
            self.assertNotIn(f'href="{caminho}"', html)

    def test_master_aprova_solicitacao(self):
        master = Usuario.objects.create_user(username='master_lista', perfil='master', telefone='43999999999')
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
        )
        self.client.force_login(master)
        resposta = self.client.post(reverse(
            'decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar'],
        ))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        self.assertTrue(self.paciente.profissionais.filter(pk=self.profissional.pk).exists())

    def test_busca_paginacao_e_arquivados(self):
        self.client.force_login(self.profissional)
        Paciente.objects.bulk_create([Paciente(nome=f'Busca {i:02d}', data_nascimento='2012-01-01', sexo='F') for i in range(13)])
        resposta = self.client.get(reverse('todos_pacientes'), {'q': 'Busca', 'page': '2'})
        self.assertEqual(len(resposta.context['page_obj']), 1)
        self.assertContains(resposta, 'Busca 12')
        self.assertNotContains(self.client.get(reverse('lista_pacientes'), {'q': 'Busca'}), 'Busca 12')
        Paciente.objects.filter(pk=self.paciente.pk).update(ativo=False)
        self.assertNotContains(self.client.get(reverse('todos_pacientes')), self.paciente.nome)
        self.assertContains(self.client.get(reverse('todos_pacientes'), {'status': 'arquivados'}), self.paciente.nome)

    def test_menu_destaca_apenas_lista_atual(self):
        self.client.force_login(self.profissional)
        for rota in ['todos_pacientes', 'lista_pacientes']:
            response = self.client.get(reverse(rota))
            self.assertEqual(response.content.decode().count('class="nav-link active"'), 1)
        self.client.force_login(self.recepcao)
        self.assertNotContains(self.client.get(reverse('lista_pacientes')), 'Meus Pacientes')
        self.assertNotContains(self.client.get(reverse('lista_pacientes')), 'Todos os Pacientes')
