from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from auditoria.models import LogAuditoria
from auditoria.services import FalhaAuditoriaObrigatoria
from financeiro.models import Contribuicao
from usuarios.models import Usuario

from .admin import ParceiroAdminForm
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

    def test_busca_por_documento_sem_formatacao(self):
        Parceiro.objects.create(**dados_parceiro(nome='Empresa Documento'))
        resposta = self.client.get(reverse('lista_parceiros'), {'q': '11222333000181'})
        self.assertContains(resposta, 'Empresa Documento')

    def test_paginacao_preserva_filtro_de_tipo(self):
        for numero in range(13):
            Parceiro.objects.create(**dados_parceiro(
                nome=f'Empresa Paginada {numero}', tipo='empresa', documento='',
            ))
        resposta = self.client.get(reverse('lista_parceiros'), {'tipo': 'empresa'})
        self.assertContains(resposta, 'tipo=empresa&amp;page=2')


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


class ParceiroTelefoneTests(TestCase):
    def test_telefone_aceita_10_e_11_digitos(self):
        for valor, esperado in [
            ('43 3333 4444', '(43) 3333-4444'),
            ('43 99999 9999', '(43) 99999-9999'),
            ('43999998888', '(43) 99999-8888'),
        ]:
            with self.subTest(valor=valor):
                form = ParceiroForm(data=dados_parceiro(telefone=valor))
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data['telefone'], esperado)

    def test_telefone_invalido_rejeitado(self):
        for valor in ['123456789', '123456789012', 'abcdefghij', '43 9999-999']:
            with self.subTest(valor=valor):
                form = ParceiroForm(data=dados_parceiro(telefone=valor))
                self.assertFalse(form.is_valid())
                self.assertIn('telefone', form.errors)
                self.assertIn('10 ou 11 números', str(form.errors['telefone']))

    def test_telefone_vazio_e_opcional(self):
        form = ParceiroForm(data=dados_parceiro(telefone=''))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['telefone'], '')


class ParceiroAdminFormTests(TestCase):
    def test_normaliza_documento_ao_salvar(self):
        form = ParceiroAdminForm(data=dados_parceiro(
            nome='Parceiro Admin', documento='52998224725', ativo='on',
        ))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['documento'], '529.982.247-25')
        parceiro = form.save()
        self.assertEqual(parceiro.documento, '529.982.247-25')
        self.assertTrue(parceiro.ativo)

    def test_duplicado_com_formatacao_diferente_e_rejeitado(self):
        Parceiro.objects.create(**dados_parceiro(documento='11.222.333/0001-81'))
        form = ParceiroAdminForm(data=dados_parceiro(
            nome='Parceiro Duplicado', documento='11222333000181', ativo='on',
        ))
        self.assertFalse(form.is_valid())
        self.assertIn(
            'Já existe um parceiro cadastrado com este documento.',
            form.errors['documento'],
        )

    def test_duplicado_com_banco_sem_mascara_e_rejeitado(self):
        parceiro = Parceiro.objects.create(**dados_parceiro(documento='11.222.333/0001-81'))
        Parceiro.objects.filter(pk=parceiro.pk).update(documento='11222333000181')
        form = ParceiroAdminForm(data=dados_parceiro(
            nome='Parceiro Duplicado', documento='11.222.333/0001-81', ativo='on',
        ))
        self.assertFalse(form.is_valid())
        self.assertIn(
            'Já existe um parceiro cadastrado com este documento.',
            form.errors['documento'],
        )


class ParceiroAdminHttpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = Usuario.objects.create_superuser(
            username='superadmin_pa01', password='SenhaAdmin2026!', perfil='admin',
        )

    def setUp(self):
        self.client.force_login(self.superuser)

    def test_cadastro_valido_no_admin_funciona(self):
        resposta = self.client.post(
            reverse('admin:parceiros_parceiro_add'),
            dados_parceiro(
                nome='Parceiro pelo Admin', documento='52998224725', ativo='on',
            ),
        )
        self.assertEqual(resposta.status_code, 302)
        parceiro = Parceiro.objects.get(nome='Parceiro pelo Admin')
        self.assertEqual(parceiro.documento, '529.982.247-25')
        self.assertTrue(parceiro.ativo)

    def test_duplicado_com_formatacao_diferente_mostra_erro_amigavel(self):
        Parceiro.objects.create(**dados_parceiro(documento='11.222.333/0001-81'))
        resposta = self.client.post(
            reverse('admin:parceiros_parceiro_add'),
            dados_parceiro(
                nome='Parceiro Duplicado', documento='11222333000181', ativo='on',
            ),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Já existe um parceiro cadastrado com este documento.')
        self.assertEqual(Parceiro.objects.count(), 1)


class AuditoriaParceiroTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_aud_parceiro', perfil='admin')

    def setUp(self):
        self.client.force_login(self.admin)

    def assert_log(self, acao, detalhes):
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, acao)
        self.assertEqual(log.usuario, self.admin)
        self.assertIsNone(log.paciente)
        self.assertEqual(log.detalhes, detalhes)
        return log

    def test_criacao_registra_autor_e_alvo(self):
        resposta = self.client.post(
            reverse('criar_parceiro'), dados_parceiro(nome='Parceiro Auditado'),
        )
        parceiro = Parceiro.objects.get(nome='Parceiro Auditado')
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PARCEIRO_CRIADO,
            {
                'alvo_id': parceiro.pk,
                'alvo_nome': 'Parceiro Auditado',
                'tipo': 'empresa',
                'ativo': True,
            },
        )

    def test_edicao_registra_campos_alterados_de_todos_os_grupos(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        resposta = self.client.post(
            reverse('editar_parceiro', args=[parceiro.pk]),
            dados_parceiro(
                nome='Parceiro Editado',
                tipo='instituto',
                documento='52998224725',
                contato_responsavel='João Novo',
                telefone='(43) 99999-8888',
                email='novo@example.com',
                endereco='Nova rua, 200',
                site='https://novo.example.com',
                como_ajudou='Novo apoio.',
                observacoes='Nova observação.',
            ),
        )
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PARCEIRO_EDITADO,
            {
                'alvo_id': parceiro.pk,
                'alvo_nome': 'Parceiro Editado',
                'tipo': 'instituto',
                'ativo': True,
                'campos_alterados': {
                    'nome': {'anterior': 'Parceiro Teste', 'novo': 'Parceiro Editado'},
                    'tipo': {'anterior': 'empresa', 'novo': 'instituto'},
                    'documento': {
                        'anterior': '11.222.333/0001-81',
                        'novo': '529.982.247-25',
                    },
                    'contato_responsavel': {
                        'anterior': 'Maria Contato',
                        'novo': 'João Novo',
                    },
                    'telefone': {
                        'anterior': '(43) 3333-4444',
                        'novo': '(43) 99999-8888',
                    },
                    'email': {
                        'anterior': 'parceiro@example.com',
                        'novo': 'novo@example.com',
                    },
                    'endereco': {
                        'anterior': 'Rua Central, 100',
                        'novo': 'Nova rua, 200',
                    },
                    'site': {
                        'anterior': 'https://parceiro.example.com',
                        'novo': 'https://novo.example.com',
                    },
                    'como_ajudou': {
                        'anterior': 'Doações e apoio às oficinas.',
                        'novo': 'Novo apoio.',
                    },
                    'observacoes': {
                        'anterior': 'Observação interna.',
                        'novo': 'Nova observação.',
                    },
                },
            },
        )

    def test_edicao_sem_mudancas_registra_campos_alterados_vazio(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        resposta = self.client.post(
            reverse('editar_parceiro', args=[parceiro.pk]), dados_parceiro(),
        )
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PARCEIRO_EDITADO)
        self.assertEqual(log.detalhes['campos_alterados'], {})

    def test_desativacao_registra_motivo_normalizado(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        resposta = self.client.post(
            reverse('alternar_ativo_parceiro', args=[parceiro.pk]),
            {'motivo': '  Encerramento   do contrato  '},
        )
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PARCEIRO_DESATIVADO,
            {
                'alvo_id': parceiro.pk,
                'alvo_nome': 'Parceiro Teste',
                'tipo': 'empresa',
                'ativo': False,
                'ativo_anterior': True,
                'motivo': 'Encerramento do contrato',
            },
        )

    def test_reativacao_registra_evento_proprio(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        parceiro.ativo = False
        parceiro.save(update_fields=['ativo'])
        resposta = self.client.post(
            reverse('alternar_ativo_parceiro', args=[parceiro.pk]),
        )
        self.assertRedirects(resposta, reverse('detalhe_parceiro', args=[parceiro.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PARCEIRO_REATIVADO,
            {
                'alvo_id': parceiro.pk,
                'alvo_nome': 'Parceiro Teste',
                'tipo': 'empresa',
                'ativo': True,
                'ativo_anterior': False,
            },
        )

    def test_falha_de_auditoria_reverte_criacao(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('criar_parceiro'),
                        dados_parceiro(nome='Parceiro Rollback'),
                    )
        self.assertFalse(Parceiro.objects.filter(nome='Parceiro Rollback').exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_edicao(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('editar_parceiro', args=[parceiro.pk]),
                        dados_parceiro(nome='Parceiro Editado'),
                    )
        parceiro.refresh_from_db()
        self.assertEqual(parceiro.nome, 'Parceiro Teste')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_desativacao(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('alternar_ativo_parceiro', args=[parceiro.pk]),
                        {'motivo': 'Motivo do rollback'},
                    )
        parceiro.refresh_from_db()
        self.assertTrue(parceiro.ativo)
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_reativacao(self):
        parceiro = Parceiro.objects.create(**dados_parceiro())
        parceiro.ativo = False
        parceiro.save(update_fields=['ativo'])
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('alternar_ativo_parceiro', args=[parceiro.pk]),
                    )
        parceiro.refresh_from_db()
        self.assertFalse(parceiro.ativo)
        self.assertFalse(LogAuditoria.objects.exists())


class DetalheParceiroPaginacaoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_pagina_parceiro', perfil='admin',
        )
        cls.parceiro = Parceiro.objects.create(nome='Parceiro Paginado')
        cls.outro = Parceiro.objects.create(nome='Outro Parceiro')
        for dia in range(1, 13):
            Contribuicao.objects.create(
                parceiro=cls.parceiro,
                valor=Decimal('10.00'),
                data=date(2026, 1, dia),
                status='recebido',
                criado_por=cls.admin,
            )
        Contribuicao.objects.create(
            parceiro=cls.outro,
            valor=Decimal('99.00'),
            data=date(2026, 2, 1),
            status='recebido',
            criado_por=cls.admin,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def url(self):
        return reverse('detalhe_parceiro', args=[self.parceiro.pk])

    def test_primeira_pagina_mostra_dez(self):
        resposta = self.client.get(self.url())
        self.assertEqual(resposta.context['total_contribuicoes'], 12)
        self.assertEqual(len(resposta.context['page_obj']), 10)
        self.assertEqual(resposta.context['page_obj'][0].data, date(2026, 1, 12))

    def test_segunda_pagina_mostra_dois_e_preserva_o_parceiro(self):
        resposta = self.client.get(self.url(), {'page': 2})
        self.assertEqual(resposta.context['parceiro'], self.parceiro)
        self.assertEqual(len(resposta.context['page_obj']), 2)
        self.assertTrue(
            all(
                contribuicao.parceiro_id == self.parceiro.pk
                for contribuicao in resposta.context['page_obj']
            ),
        )
        self.assertNotContains(resposta, 'Outro Parceiro')

    def test_parceiro_sem_contribuicoes_mostra_mensagem_vazia(self):
        vazio = Parceiro.objects.create(nome='Parceiro Sem Contribuicoes')
        resposta = self.client.get(reverse('detalhe_parceiro', args=[vazio.pk]))
        self.assertContains(resposta, 'Nenhuma contribuição registrada.')
        self.assertFalse(resposta.context['page_obj'].has_other_pages())
