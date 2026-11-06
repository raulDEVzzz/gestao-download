from django.test import TestCase
from django.urls import reverse

from usuarios.models import Usuario

from .forms import ParceiroForm
from .models import Parceiro


def dados_parceiro(**extras):
    dados = dict(
        nome='Parceiro Teste',
        tipo='empresa',
        documento='11.222.333/0001-81',
        contato_responsavel='Maria Contato',
        telefone='(43) 3333-4444',
        email='parceiro@example.com',
        endereco='Rua Central, 100',
        site='https://parceiro.example.com',
        como_ajudou='Doações e apoio às oficinas.',
        observacoes='Observação interna.',
    )
    dados.update(extras)
    return dados


class ParceiroPermissoesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.parceiro = Parceiro.objects.create(**dados_parceiro())
        cls.admin = Usuario.objects.create_user(username='admin_parceiro', perfil='admin')
        cls.profissional = Usuario.objects.create_user(username='prof_parceiro', perfil='profissional')
        cls.recepcao = Usuario.objects.create_user(username='recep_parceiro', perfil='recepcionista')

    def rotas_get(self):
        return [
            ('lista_parceiros', {}),
            ('criar_parceiro', {}),
            ('detalhe_parceiro', {'pk': self.parceiro.pk}),
            ('editar_parceiro', {'pk': self.parceiro.pk}),
        ]

    def test_profissional_recebe_403(self):
        self.client.force_login(self.profissional)
        for nome, kwargs in self.rotas_get():
            with self.subTest(rota=nome):
                self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 403)
                self.assertEqual(
                    self.client.post(reverse(nome, kwargs=kwargs), dados_parceiro()).status_code, 403,
                )
        self.assertEqual(
            self.client.post(reverse('alternar_ativo_parceiro', args=[self.parceiro.pk])).status_code, 403,
        )
        self.parceiro.refresh_from_db()
        self.assertTrue(self.parceiro.ativo)
        self.assertEqual(Parceiro.objects.count(), 1)

    def test_recepcao_tem_acesso_total_aos_parceiros(self):
        self.client.force_login(self.recepcao)
        for nome, kwargs in self.rotas_get():
            with self.subTest(rota=nome):
                self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 200)

        resposta = self.client.post(
            reverse('criar_parceiro'),
            dados_parceiro(nome='Parceiro da Recepção', documento=''),
        )
        parceiro = Parceiro.objects.get(nome='Parceiro da Recepção')
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))

        dados = dados_parceiro(nome='Parceiro da Recepção Editado', documento='')
        resposta = self.client.post(reverse('editar_parceiro', args=[parceiro.pk]), dados)
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        parceiro.refresh_from_db()
        self.assertEqual(parceiro.nome, 'Parceiro da Recepção Editado')

        resposta = self.client.post(reverse('alternar_ativo_parceiro', args=[parceiro.pk]))
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        parceiro.refresh_from_db()
        self.assertFalse(parceiro.ativo)

    def test_menu_aparece_para_admin_e_recepcao(self):
        for usuario, visivel in [
            (self.admin, True),
            (self.profissional, False),
            (self.recepcao, True),
        ]:
            self.client.force_login(usuario)
            resposta = self.client.get(reverse('dashboard'))
            if visivel:
                self.assertContains(resposta, reverse('lista_parceiros'))
            else:
                self.assertNotContains(resposta, reverse('lista_parceiros'))


class ParceiroCrudTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_crud_parceiro', perfil='admin')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_admin_cria_edita_e_ve_detalhe(self):
        resposta = self.client.post(reverse('criar_parceiro'), dados_parceiro(nome='Instituto Nova Vida'))
        parceiro = Parceiro.objects.get(nome='Instituto Nova Vida')
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        self.assertEqual(parceiro.documento, '11.222.333/0001-81')
        self.assertTrue(parceiro.ativo)
        self.assertContains(self.client.get(reverse('detalhe_parceiro', args=[parceiro.pk])), 'Doações e apoio às oficinas.')

        dados = dados_parceiro(nome='Instituto Nova Vida Renomeado')
        resposta = self.client.post(reverse('editar_parceiro', args=[parceiro.pk]), dados)
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        parceiro.refresh_from_db()
        self.assertEqual(parceiro.nome, 'Instituto Nova Vida Renomeado')

    def test_desativar_preserva_registro_e_remove_da_lista_de_ativos(self):
        parceiro = Parceiro.objects.create(**dados_parceiro(nome='Parceiro Ativo'))
        resposta = self.client.post(reverse('alternar_ativo_parceiro', args=[parceiro.pk]))
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        parceiro.refresh_from_db()
        self.assertFalse(parceiro.ativo)
        self.assertTrue(Parceiro.objects.filter(pk=parceiro.pk).exists())
        self.assertNotContains(self.client.get(reverse('lista_parceiros')), 'Parceiro Ativo')
        self.assertContains(self.client.get(reverse('lista_parceiros'), {'ativo': 'inativos'}), 'Parceiro Ativo')
        self.assertContains(self.client.get(reverse('detalhe_parceiro', args=[parceiro.pk])), 'Parceiro Ativo')

        self.client.post(reverse('alternar_ativo_parceiro', args=[parceiro.pk]))
        parceiro.refresh_from_db()
        self.assertTrue(parceiro.ativo)
        self.assertContains(self.client.get(reverse('lista_parceiros')), 'Parceiro Ativo')

    def test_lista_filtra_por_tipo_e_status(self):
        Parceiro.objects.create(**dados_parceiro(nome='Empresa Ativa', tipo='empresa', documento=''))
        Parceiro.objects.create(**dados_parceiro(nome='Instituto Ativo', tipo='instituto', documento=''))
        inativo = Parceiro.objects.create(**dados_parceiro(nome='Empresa Inativa', tipo='empresa', documento=''))
        inativo.ativo = False
        inativo.save(update_fields=['ativo'])

        resposta = self.client.get(reverse('lista_parceiros'), {'tipo': 'empresa'})
        self.assertContains(resposta, 'Empresa Ativa')
        self.assertNotContains(resposta, 'Instituto Ativo')
        self.assertNotContains(resposta, 'Empresa Inativa')

        resposta = self.client.get(reverse('lista_parceiros'), {'ativo': 'inativos'})
        self.assertContains(resposta, 'Empresa Inativa')
        self.assertNotContains(resposta, 'Empresa Ativa')

    def test_busca_ignora_acento_e_caixa(self):
        Parceiro.objects.create(**dados_parceiro(nome='Instituto João', tipo='instituto'))
        for termo in ['joao', 'JOAO', 'João', 'JOÃO']:
            resposta = self.client.get(reverse('lista_parceiros'), {'q': termo})
            self.assertContains(resposta, 'Instituto João')


class ParceiroDocumentoTests(TestCase):
    def test_documento_duplicado_rejeitado(self):
        Parceiro.objects.create(**dados_parceiro(documento='11.222.333/0001-81'))
        form = ParceiroForm(data=dados_parceiro(nome='Outro parceiro'))
        self.assertFalse(form.is_valid())
        self.assertIn('documento', form.errors)

    def test_documento_duplicado_normalizado_rejeitado(self):
        Parceiro.objects.create(**dados_parceiro(documento='11222333000181'))
        form = ParceiroForm(data=dados_parceiro(nome='Outro parceiro', documento='11.222.333/0001-81'))
        self.assertFalse(form.is_valid())
        self.assertIn('documento', form.errors)

    def test_mesmo_documento_ao_editar_e_aceito(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        form = ParceiroForm(data=dados_parceiro(), instance=parceiro)
        self.assertTrue(form.is_valid(), form.errors)

    def test_documento_e_opcional(self):
        form = ParceiroForm(data=dados_parceiro(documento=''))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data['documento'])

    def test_documento_invalido_rejeitado(self):
        for documento in ['111.111.111-11', '11.222.333/0001-80', '123']:
            form = ParceiroForm(data=dados_parceiro(documento=documento))
            self.assertFalse(form.is_valid())
            self.assertIn('documento', form.errors)

    def test_cpf_valido_e_formatado(self):
        form = ParceiroForm(data=dados_parceiro(documento='52998224725'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['documento'], '529.982.247-25')
