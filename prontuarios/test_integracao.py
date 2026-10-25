from django.test import TestCase
from django.urls import reverse
from usuarios.models import Usuario
from pacientes.models import Paciente
from pacientes.forms import PacienteForm
from .models import Prontuario


class IntegracaoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='master', perfil='master', password='123')
        cls.prof = Usuario.objects.create_user(username='equipe', perfil='profissional')
        cls.autor = Usuario.objects.create_user(username='autor', perfil='profissional')
        cls.recepcao = Usuario.objects.create_user(username='recepcao', perfil='recepcionista')
        cls.paciente = Paciente.objects.create(nome='Paciente autorizado', data_nascimento='2010-01-02', sexo='F')
        cls.paciente.profissionais.add(cls.prof, cls.autor)
        cls.outro = Paciente.objects.create(nome='Paciente oculto', data_nascimento='2010-01-02', sexo='F')
        cls.registro = Prontuario.objects.create(paciente=cls.paciente, profissional=cls.autor, data_consulta='2026-01-02', evolucao='Texto <teste> & seguro', evolucao_fisica='DIMENSAO_FISICA')

    def test_menu_de_relatorios_visivel_apenas_para_admin_e_profissional(self):
        self.client.force_login(self.recepcao)
        self.assertNotContains(self.client.get(reverse('dashboard')), reverse('relatorios_prontuarios'))
        for usuario in [self.prof, self.admin]:
            self.client.force_login(usuario)
            self.assertContains(self.client.get(reverse('dashboard')), reverse('relatorios_prontuarios'))

    def test_busca_nascimento_respeita_vinculo(self):
        self.client.force_login(self.prof)
        for data in ['02/01/2010', '2010-01-02']:
            response = self.client.get(reverse('lista_pacientes'), {'q': data})
            self.assertContains(response, self.paciente.nome)
            self.assertNotContains(response, self.outro.nome)

    def test_login_destino_e_logout(self):
        response = self.client.post(reverse('login') + '?next=https://externo.example', {'username': 'master', 'password': '123'})
        self.assertRedirects(response, reverse('dashboard'))
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertEqual(self.client.post(reverse('logout')).status_code, 302)
        response = self.client.post(reverse('login') + '?next=/pacientes/', {'username': 'master', 'password': '123'})
        self.assertRedirects(response, '/pacientes/')

    def test_cpf_duplicado_normalizado_e_vazios(self):
        Paciente.objects.filter(pk=self.paciente.pk).update(cpf='111.444.777-35')
        dados = dict(nome='Novo', data_nascimento='2010-01-01', sexo='F', nome_responsavel='Responsável', telefone_responsavel='43999999999', telefone='43999999999', parentesco_responsavel='Mãe', cpf='11144477735')
        form = PacienteForm(data=dados)
        self.assertFalse(form.is_valid())
        self.assertIn('cpf', form.errors)
        self.assertEqual(Paciente.objects.filter(cpf__isnull=True).count(), 1)

    def test_novos_campos_salvos(self):
        self.client.force_login(self.autor)
        response = self.client.post(reverse('editar_prontuario', args=[self.registro.pk]), dict(tipo_consulta='retorno', data_consulta='2026-01-02', evolucao='Geral', evolucao_fisica='Física', evolucao_cognitiva='Cognitiva', evolucao_comportamental='Comportamental', motivo_alteracao='Complemento das dimensões do atendimento.'))
        self.assertEqual(response.status_code, 302)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao_cognitiva, 'Cognitiva')
        self.assertContains(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])), 'Comportamental')
