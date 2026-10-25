from django.test import TestCase
from django.urls import reverse

from pacientes.models import Paciente
from prontuarios.models import Prontuario, VersaoProntuario
from usuarios.models import Usuario


class AutoriaProntuarioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_autoria', perfil='admin')
        cls.master = Usuario.objects.create_user(username='master_autoria', perfil='master')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_autoria', perfil='recepcionista')
        cls.prof = Usuario.objects.create_user(username='prof_autoria', perfil='profissional')
        cls.paciente = Paciente.objects.create(
            nome='Paciente autoria', data_nascimento='2010-01-01', sexo='F',
            telefone='43999999999', nome_responsavel='Responsavel',
            parentesco_responsavel='Mae', telefone_responsavel='43999999999',
        )
        cls.paciente.profissionais.add(cls.prof)
        cls.registro = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.prof,
            data_consulta='2026-01-01', evolucao='EVOLUCAO_ORIGINAL',
        )

    def dados(self, evolucao='NOVO_REGISTRO', motivo=''):
        return {
            'tipo_consulta': 'retorno',
            'data_consulta': '2026-01-02',
            'evolucao': evolucao,
            'motivo_alteracao': motivo,
        }

    def test_somente_profissional_cria_prontuario(self):
        self.client.force_login(self.prof)
        resposta = self.client.post(
            reverse('criar_prontuario', args=[self.paciente.pk]), self.dados(),
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(Prontuario.objects.filter(
            paciente=self.paciente, profissional=self.prof, evolucao='NOVO_REGISTRO',
        ).exists())

    def test_admin_master_e_recepcao_nao_criam_prontuario(self):
        for usuario in [self.admin, self.master, self.recepcao]:
            self.client.force_login(usuario)
            resposta = self.client.post(
                reverse('criar_prontuario', args=[self.paciente.pk]), self.dados(),
            )
            self.assertEqual(resposta.status_code, 403)
        self.assertEqual(Prontuario.objects.count(), 1)

    def test_botao_de_criacao_visivel_apenas_para_profissional(self):
        url = reverse('criar_prontuario', args=[self.paciente.pk])
        self.client.force_login(self.prof)
        self.assertContains(self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk])), url)
        for usuario in [self.admin, self.master, self.recepcao]:
            self.client.force_login(usuario)
            self.assertNotContains(
                self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk])), url,
            )

    def test_admin_edita_com_motivo_e_preserva_profissional_original(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_prontuario', args=[self.registro.pk]),
            self.dados(evolucao='EVOLUCAO_ADMIN', motivo='Correção administrativa'),
        )
        self.assertEqual(resposta.status_code, 302)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_ADMIN')
        self.assertEqual(self.registro.profissional, self.prof)
        versao = VersaoProntuario.objects.get(prontuario=self.registro)
        self.assertEqual(versao.acao, 'edicao')
        self.assertEqual(versao.motivo, 'Correção administrativa')
        self.assertEqual(versao.alterado_por, self.admin)

    def test_master_edita_com_motivo(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('editar_prontuario', args=[self.registro.pk]),
            self.dados(evolucao='EVOLUCAO_MASTER', motivo='Revisão do master'),
        )
        self.assertEqual(resposta.status_code, 302)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.profissional, self.prof)
        self.assertTrue(self.registro.versoes.filter(alterado_por=self.master).exists())

    def test_formulario_de_edicao_expoe_campo_de_motivo(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('editar_prontuario', args=[self.registro.pk]))
        self.assertContains(resposta, 'id_motivo_alteracao')

    def test_formulario_de_criacao_nao_expoe_motivo(self):
        self.client.force_login(self.prof)
        resposta = self.client.get(reverse('criar_prontuario', args=[self.paciente.pk]))
        self.assertNotContains(resposta, 'id_motivo_alteracao')

    def test_admin_edicao_sem_motivo_rejeitada(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_prontuario', args=[self.registro.pk]),
            self.dados(evolucao='EVOLUCAO_SEM_MOTIVO', motivo=''),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('motivo_alteracao', resposta.context['form'].errors)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_ORIGINAL')
