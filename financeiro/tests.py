from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from auditoria.models import LogAuditoria
from auditoria.services import FalhaAuditoriaObrigatoria
from parceiros.models import Parceiro
from usuarios.models import Usuario

from .forms import CancelamentoForm, ContribuicaoForm, DespesaForm, ProjetoForm
from .models import Contribuicao, Despesa, Projeto


def dados_projeto(**extras):
    dados = dict(
        nome='Projeto Teste',
        descricao='Projeto de teste',
        data_inicio='2026-01-01',
        data_fim='2026-12-31',
        orcamento_previsto='10000.00',
        status='ativo',
        parceiros=[],
    )
    dados.update(extras)
    return dados


def dados_contribuicao(**extras):
    dados = dict(
        parceiro='',
        doador_nome='Doador Teste',
        projeto='',
        valor='500.00',
        data='2026-01-10',
        forma_pagamento='pix',
        status='recebido',
        observacoes='',
    )
    dados.update(extras)
    return dados


def dados_despesa(**extras):
    dados = dict(
        descricao='Despesa Teste',
        categoria='material',
        projeto='',
        fornecedor='Fornecedor Teste',
        valor='100.00',
        data='2026-01-10',
        forma_pagamento='pix',
        status='pago',
        observacoes='',
    )
    dados.update(extras)
    return dados


def criar_contribuicao(usuario, **extras):
    dados = dados_contribuicao(**extras)
    dados['valor'] = Decimal(dados['valor'])
    dados['data'] = date.fromisoformat(dados['data'])
    dados['parceiro'] = dados['parceiro'] or None
    dados['projeto'] = dados['projeto'] or None
    return Contribuicao.objects.create(criado_por=usuario, **dados)


def criar_despesa(usuario, **extras):
    dados = dados_despesa(**extras)
    dados['valor'] = Decimal(dados['valor'])
    dados['data'] = date.fromisoformat(dados['data'])
    dados['projeto'] = dados['projeto'] or None
    return Despesa.objects.create(criado_por=usuario, **dados)


class FinanceiroPermissoesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_financeiro', perfil='admin')
        cls.master = Usuario.objects.create_user(username='master_financeiro', perfil='master')
        cls.profissional = Usuario.objects.create_user(username='prof_financeiro', perfil='profissional')
        cls.recepcao = Usuario.objects.create_user(username='recep_financeiro', perfil='recepcionista')
        cls.projeto = Projeto.objects.create(nome='Projeto Permissao', status='ativo')
        cls.contribuicao = Contribuicao.objects.create(
            doador_nome='Doador', projeto=cls.projeto, valor=Decimal('100.00'),
            data=date(2026, 1, 1), status='recebido', criado_por=cls.admin,
        )
        cls.despesa = Despesa.objects.create(
            descricao='Despesa', projeto=cls.projeto, valor=Decimal('50.00'),
            data=date(2026, 1, 1), status='pago', criado_por=cls.admin,
        )

    def rotas_leitura(self):
        return [
            ('dashboard_financeiro', {}),
            ('lista_projetos', {}),
            ('detalhe_projeto', {'pk': self.projeto.pk}),
            ('lista_contribuicoes', {}),
            ('detalhe_contribuicao', {'pk': self.contribuicao.pk}),
            ('lista_despesas', {}),
            ('detalhe_despesa', {'pk': self.despesa.pk}),
        ]

    def rotas_escrita(self):
        return [
            ('criar_projeto', {}),
            ('editar_projeto', {'pk': self.projeto.pk}),
            ('criar_contribuicao', {}),
            ('editar_contribuicao', {'pk': self.contribuicao.pk}),
            ('criar_despesa', {}),
            ('editar_despesa', {'pk': self.despesa.pk}),
        ]

    def rotas_projetos(self):
        return [
            ('lista_projetos', {}),
            ('criar_projeto', {}),
            ('detalhe_projeto', {'pk': self.projeto.pk}),
            ('editar_projeto', {'pk': self.projeto.pk}),
        ]

    def test_admin_e_master_acessam_rotas_de_projetos(self):
        for usuario in [self.admin, self.master]:
            self.client.force_login(usuario)
            for nome, kwargs in self.rotas_projetos():
                with self.subTest(usuario=usuario.username, rota=nome):
                    self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 200)

    def test_profissional_recebe_403_nas_rotas_de_projetos(self):
        self.client.force_login(self.profissional)
        for nome, kwargs in self.rotas_projetos():
            with self.subTest(rota=nome):
                self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 403)

    def test_profissional_recebe_403(self):
        self.client.force_login(self.profissional)
        for nome, kwargs in self.rotas_leitura() + self.rotas_escrita():
            with self.subTest(rota=nome):
                self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 403)
                self.assertEqual(self.client.post(reverse(nome, kwargs=kwargs), {}).status_code, 403)
        for nome, kwargs in [
            ('cancelar_contribuicao', {'pk': self.contribuicao.pk}),
            ('cancelar_despesa', {'pk': self.despesa.pk}),
            ('alternar_ativo_projeto', {'pk': self.projeto.pk}),
        ]:
            self.assertEqual(self.client.post(reverse(nome, kwargs=kwargs)).status_code, 403)
        self.assertEqual(Contribuicao.objects.count(), 1)
        self.assertEqual(Despesa.objects.count(), 1)
        self.projeto.refresh_from_db()
        self.assertTrue(self.projeto.ativo)

    def test_recepcao_acessa_rotas_de_leitura_do_financeiro(self):
        self.client.force_login(self.recepcao)
        for nome, kwargs in self.rotas_leitura():
            with self.subTest(rota=nome):
                self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 200)

    def test_recepcao_acessa_formularios_de_escrita(self):
        self.client.force_login(self.recepcao)
        for nome, kwargs in self.rotas_escrita():
            with self.subTest(rota=nome):
                self.assertEqual(self.client.get(reverse(nome, kwargs=kwargs)).status_code, 200)

    def test_recepcao_cria_edita_e_cancela_lancamentos(self):
        self.client.force_login(self.recepcao)

        resposta = self.client.post(reverse('criar_projeto'), dados_projeto(nome='Projeto da Recepção'))
        projeto = Projeto.objects.get(nome='Projeto da Recepção')
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))

        resposta = self.client.post(reverse('criar_contribuicao'), dados_contribuicao(
            doador_nome='Doador da Recepção', projeto=projeto.pk,
        ))
        contribuicao = Contribuicao.objects.get(doador_nome='Doador da Recepção')
        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )

        resposta = self.client.post(reverse('criar_despesa'), dados_despesa(
            descricao='Despesa da Recepção', projeto=projeto.pk,
        ))
        despesa = Despesa.objects.get(descricao='Despesa da Recepção')
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))

        resposta = self.client.post(
            reverse('editar_projeto', args=[projeto.pk]),
            dados_projeto(nome='Projeto da Recepção Editado'),
        )
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))

        resposta = self.client.post(
            reverse('editar_contribuicao', args=[contribuicao.pk]),
            dados_contribuicao(doador_nome='Doador da Recepção Editado', projeto=projeto.pk),
        )
        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )

        resposta = self.client.post(
            reverse('editar_despesa', args=[despesa.pk]),
            dados_despesa(descricao='Despesa da Recepção Editada', projeto=projeto.pk),
        )
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))

        self.assertEqual(
            self.client.post(
                reverse('cancelar_contribuicao', args=[contribuicao.pk]),
                {'motivo': 'Motivo da recepção'},
            ).status_code,
            302,
        )
        self.assertEqual(
            self.client.post(
                reverse('cancelar_despesa', args=[despesa.pk]),
                {'motivo': 'Motivo da recepção'},
            ).status_code,
            302,
        )
        self.assertEqual(
            self.client.post(reverse('alternar_ativo_projeto', args=[projeto.pk])).status_code,
            302,
        )
        contribuicao.refresh_from_db()
        despesa.refresh_from_db()
        projeto.refresh_from_db()
        self.assertEqual(contribuicao.status, 'cancelado')
        self.assertEqual(despesa.status, 'cancelado')
        self.assertFalse(projeto.ativo)

    def test_recepcao_ve_botoes_de_gestao_financeira(self):
        self.client.force_login(self.recepcao)
        resposta = self.client.get(reverse('dashboard_financeiro'))
        for nome in ['criar_projeto', 'criar_contribuicao', 'criar_despesa']:
            self.assertContains(resposta, reverse(nome))

        resposta = self.client.get(reverse('detalhe_projeto', args=[self.projeto.pk]))
        for nome, kwargs in [
            ('editar_projeto', {'pk': self.projeto.pk}),
            ('alternar_ativo_projeto', {'pk': self.projeto.pk}),
            ('criar_contribuicao', {}),
            ('criar_despesa', {}),
        ]:
            self.assertContains(resposta, reverse(nome, kwargs=kwargs))

    def test_admin_e_master_acessam(self):
        for usuario in [self.admin, self.master]:
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(reverse('dashboard_financeiro')).status_code, 200)
            self.assertEqual(self.client.get(reverse('lista_projetos')).status_code, 200)

    def test_menu_aparece_para_admin_master_e_recepcao(self):
        for usuario, visivel in [
            (self.admin, True),
            (self.master, True),
            (self.profissional, False),
            (self.recepcao, True),
        ]:
            self.client.force_login(usuario)
            resposta = self.client.get(reverse('dashboard'))
            if visivel:
                self.assertContains(resposta, reverse('dashboard_financeiro'))
                self.assertContains(resposta, 'bi-buildings')
            else:
                self.assertNotContains(resposta, reverse('dashboard_financeiro'))
                self.assertNotContains(resposta, 'bi-buildings')


class DashboardFinanceiroTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_dashboard_fin', perfil='admin')
        cls.projeto = Projeto.objects.create(nome='Projeto Dashboard', status='ativo')

    def test_totais_e_saldo_do_projeto(self):
        criar_contribuicao(self.admin, projeto=self.projeto, valor='500.00')
        criar_despesa(self.admin, projeto=self.projeto, valor='100.00')
        criar_despesa(self.admin, projeto=self.projeto, valor='50.00')

        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'))

        self.assertEqual(resposta.context['total_recebido'], Decimal('500.00'))
        self.assertEqual(resposta.context['total_pago'], Decimal('150.00'))
        self.assertEqual(resposta.context['saldo'], Decimal('350.00'))
        linha = next(item for item in resposta.context['por_projeto'] if item['projeto'] and item['projeto'].pk == self.projeto.pk)
        self.assertEqual(linha['recebido'], Decimal('500.00'))
        self.assertEqual(linha['custo'], Decimal('150.00'))
        self.assertEqual(linha['saldo'], Decimal('350.00'))
        self.assertContains(resposta, 'R$ 500,00')
        self.assertContains(resposta, 'R$ 150,00')
        self.assertContains(resposta, 'R$ 350,00')

    def test_cancelado_e_previsto_nao_entram_nos_totais(self):
        criar_contribuicao(self.admin, projeto=self.projeto, valor='500.00', status='recebido')
        criar_contribuicao(self.admin, projeto=self.projeto, valor='1000.00', status='previsto')
        criar_contribuicao(self.admin, projeto=self.projeto, valor='700.00', status='cancelado')
        criar_despesa(self.admin, projeto=self.projeto, valor='100.00', status='pago')
        criar_despesa(self.admin, projeto=self.projeto, valor='200.00', status='previsto')
        criar_despesa(self.admin, projeto=self.projeto, valor='300.00', status='cancelado')

        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'))

        self.assertEqual(resposta.context['total_recebido'], Decimal('500.00'))
        self.assertEqual(resposta.context['total_pago'], Decimal('100.00'))
        self.assertEqual(resposta.context['saldo'], Decimal('400.00'))
        linha = next(item for item in resposta.context['por_projeto'] if item['projeto'] and item['projeto'].pk == self.projeto.pk)
        self.assertEqual(linha['recebido'], Decimal('500.00'))
        self.assertEqual(linha['custo'], Decimal('100.00'))
        self.assertEqual(linha['saldo'], Decimal('400.00'))

    def test_lancamento_sem_projeto_cai_em_sem_projeto(self):
        criar_contribuicao(self.admin, projeto=None, valor='70.00')
        criar_despesa(self.admin, projeto=None, valor='20.00')

        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'))

        self.assertEqual(resposta.context['total_recebido'], Decimal('70.00'))
        self.assertEqual(resposta.context['total_pago'], Decimal('20.00'))
        self.assertEqual(resposta.context['saldo'], Decimal('50.00'))
        linha = next(item for item in resposta.context['por_projeto'] if item['projeto'] is None)
        self.assertEqual(linha['recebido'], Decimal('70.00'))
        self.assertEqual(linha['custo'], Decimal('20.00'))
        self.assertEqual(linha['saldo'], Decimal('50.00'))
        self.assertContains(resposta, 'Sem projeto')

    def test_filtros_por_periodo_e_projeto(self):
        projeto_b = Projeto.objects.create(nome='Projeto B', status='ativo')
        criar_contribuicao(self.admin, projeto=self.projeto, valor='100.00', data='2026-01-10')
        criar_contribuicao(self.admin, projeto=projeto_b, valor='200.00', data='2026-02-10')
        criar_despesa(self.admin, projeto=self.projeto, valor='50.00', data='2026-01-15')
        criar_despesa(self.admin, projeto=projeto_b, valor='80.00', data='2026-02-15')

        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'), {
            'data_inicio': '2026-01-01',
            'data_fim': '2026-01-31',
        })
        self.assertEqual(resposta.context['total_recebido'], Decimal('100.00'))
        self.assertEqual(resposta.context['total_pago'], Decimal('50.00'))
        self.assertEqual(resposta.context['saldo'], Decimal('50.00'))

        resposta = self.client.get(reverse('dashboard_financeiro'), {'projeto': projeto_b.pk})
        self.assertEqual(resposta.context['total_recebido'], Decimal('200.00'))
        self.assertEqual(resposta.context['total_pago'], Decimal('80.00'))
        self.assertEqual(resposta.context['saldo'], Decimal('120.00'))
        self.assertEqual(len(resposta.context['por_projeto']), 1)
        self.assertEqual(resposta.context['por_projeto'][0]['projeto'], projeto_b)

    def test_formata_valores_em_moeda_brasileira(self):
        criar_contribuicao(self.admin, projeto=self.projeto, valor='1234.56')
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'))
        self.assertContains(resposta, 'R$ 1.234,56')

    def test_dashboard_rejeita_projeto_inativo(self):
        inativo = Projeto.objects.create(nome='Projeto Inativo', ativo=False)
        self.client.force_login(self.admin)
        resposta = self.client.get(
            reverse('dashboard_financeiro'), {'projeto': inativo.pk},
        )
        self.assertEqual(resposta.status_code, 404)

    def test_dashboard_sem_filtro_oculta_projeto_inativo(self):
        inativo = Projeto.objects.create(
            nome='Projeto Inativo Oculto', status='ativo', ativo=False,
        )
        criar_contribuicao(self.admin, projeto=inativo, valor='999.00')
        criar_despesa(self.admin, projeto=inativo, valor='111.00')
        criar_contribuicao(self.admin, projeto=self.projeto, valor='10.00')

        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'))

        self.assertNotContains(resposta, 'Projeto Inativo Oculto')
        self.assertContains(resposta, 'Projeto Dashboard')
        self.assertNotIn(inativo, list(resposta.context['projetos']))
        self.assertEqual(
            [linha['projeto'] for linha in resposta.context['por_projeto']
             if linha['projeto'] is not None],
            [self.projeto],
        )
        # Totais acompanham apenas os projetos visíveis (ativos + sem projeto).
        self.assertEqual(resposta.context['total_recebido'], Decimal('10.00'))
        self.assertEqual(resposta.context['total_pago'], Decimal('0.00'))

    def test_dashboard_exibe_links_para_projetos(self):
        criar_contribuicao(self.admin, projeto=self.projeto, valor='10.00')
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard_financeiro'))
        self.assertContains(resposta, reverse('criar_projeto'))
        self.assertContains(resposta, reverse('lista_projetos'))
        self.assertContains(resposta, reverse('detalhe_projeto', args=[self.projeto.pk]))
        self.assertContains(resposta, 'Novo Projeto')
        self.assertContains(resposta, 'Ver projetos')


class FormulariosFinanceirosTests(TestCase):
    def test_contribuicao_rejeita_valor_zero_ou_negativo(self):
        for valor in ['0', '-1', '0.00']:
            form = ContribuicaoForm(data=dados_contribuicao(valor=valor))
            self.assertFalse(form.is_valid())
            self.assertIn('valor', form.errors)
        form = ContribuicaoForm(data=dados_contribuicao(valor='0.01'))
        self.assertTrue(form.is_valid(), form.errors)

    def test_despesa_rejeita_valor_zero_ou_negativo(self):
        for valor in ['0', '-1', '0.00']:
            form = DespesaForm(data=dados_despesa(valor=valor))
            self.assertFalse(form.is_valid())
            self.assertIn('valor', form.errors)
        form = DespesaForm(data=dados_despesa(valor='0.01'))
        self.assertTrue(form.is_valid(), form.errors)

    def test_formularios_oferecem_apenas_projetos_ativos(self):
        ativo = Projeto.objects.create(nome='Projeto Ativo Form', status='ativo')
        inativo = Projeto.objects.create(
            nome='Projeto Inativo Form', status='ativo', ativo=False,
        )
        for form_class in (ContribuicaoForm, DespesaForm):
            with self.subTest(formulario=form_class.__name__):
                opcoes = list(form_class().fields['projeto'].queryset)
                self.assertIn(ativo, opcoes)
                self.assertNotIn(inativo, opcoes)

    def test_formulario_mantem_projeto_inativo_ja_vinculado(self):
        admin = Usuario.objects.create_user(username='admin_form_inativo', perfil='admin')
        inativo = Projeto.objects.create(
            nome='Projeto Inativo Vinculado', status='ativo', ativo=False,
        )
        contribuicao = criar_contribuicao(admin, projeto=inativo, valor='10.00')
        despesa = criar_despesa(admin, projeto=inativo, valor='10.00')
        self.assertIn(
            inativo,
            list(ContribuicaoForm(instance=contribuicao).fields['projeto'].queryset),
        )
        self.assertIn(
            inativo,
            list(DespesaForm(instance=despesa).fields['projeto'].queryset),
        )

    def test_formularios_nao_permitem_definir_status_cancelado(self):
        for form_class, dados in [
            (ContribuicaoForm, dados_contribuicao(status='cancelado')),
            (DespesaForm, dados_despesa(status='cancelado')),
        ]:
            with self.subTest(form=form_class.__name__):
                form = form_class(data=dados)
                self.assertFalse(form.is_valid())
                self.assertIn('status', form.errors)
                self.assertNotIn('cancelado', dict(form.fields['status'].choices))

    def test_contribuicao_exige_parceiro_ou_doador(self):
        form = ContribuicaoForm(data=dados_contribuicao(parceiro='', doador_nome=''))
        self.assertFalse(form.is_valid())
        self.assertIn('doador_nome', form.errors)

        parceiro = Parceiro.objects.create(nome='Parceiro Form')
        form = ContribuicaoForm(data=dados_contribuicao(parceiro=parceiro.pk, doador_nome=''))
        self.assertTrue(form.is_valid(), form.errors)

        form = ContribuicaoForm(data=dados_contribuicao(parceiro='', doador_nome='Doador Avulso'))
        self.assertTrue(form.is_valid(), form.errors)

    def test_valor_aceita_formato_brasileiro(self):
        form = ContribuicaoForm(data=dados_contribuicao(valor='1.234,56'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['valor'], Decimal('1234.56'))

    def test_projeto_rejeita_data_fim_anterior_ao_inicio(self):
        form = ProjetoForm(data=dados_projeto(data_inicio='2026-02-01', data_fim='2026-01-01'))
        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors() or 'data_fim' in form.errors)

    def test_cancelamento_exige_motivo_nao_vazio(self):
        for dados in ({}, {'motivo': ''}, {'motivo': '   '}, {'motivo': '\n\t '}):
            with self.subTest(dados=dados):
                form = CancelamentoForm(data=dados)
                self.assertFalse(form.is_valid())
                self.assertIn('motivo', form.errors)

    def test_cancelamento_rejeita_motivo_acima_de_500_caracteres(self):
        form = CancelamentoForm(data={'motivo': 'a' * 501})
        self.assertFalse(form.is_valid())
        self.assertIn('motivo', form.errors)

    def test_cancelamento_normaliza_espacos_do_motivo(self):
        form = CancelamentoForm(data={'motivo': '  Doador   desistiu\n do apoio  '})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['motivo'], 'Doador desistiu do apoio')


class CrudFinanceiroTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_crud_fin', perfil='admin')
        cls.parceiro = Parceiro.objects.create(nome='Parceiro Financeiro')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_admin_cria_e_edita_projeto(self):
        resposta = self.client.post(reverse('criar_projeto'), dados_projeto(
            nome='Projeto Educação', parceiros=[self.parceiro.pk], orcamento_previsto='10.000,00',
        ))
        projeto = Projeto.objects.get(nome='Projeto Educação')
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))
        self.assertEqual(projeto.orcamento_previsto, Decimal('10000.00'))
        self.assertEqual(projeto.data_inicio, date(2026, 1, 1))
        self.assertEqual(list(projeto.parceiros.all()), [self.parceiro])
        self.assertContains(self.client.get(reverse('detalhe_projeto', args=[projeto.pk])), 'Projeto Educação')

        resposta = self.client.post(reverse('editar_projeto', args=[projeto.pk]), dados_projeto(
            nome='Projeto Educação Renomeado', status='encerrado', parceiros=[],
        ))
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))
        projeto.refresh_from_db()
        self.assertEqual(projeto.nome, 'Projeto Educação Renomeado')
        self.assertEqual(projeto.status, 'encerrado')
        self.assertFalse(projeto.parceiros.exists())

    def test_admin_cria_contribuicao_e_registra_criador(self):
        projeto = Projeto.objects.create(nome='Projeto Contribuicao', status='ativo')
        resposta = self.client.post(reverse('criar_contribuicao'), dados_contribuicao(
            parceiro=self.parceiro.pk, doador_nome='', projeto=projeto.pk, valor='500,00',
        ))
        contribuicao = Contribuicao.objects.get()
        self.assertRedirects(resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]))
        self.assertEqual(contribuicao.criado_por, self.admin)
        self.assertEqual(contribuicao.valor, Decimal('500.00'))
        self.assertEqual(contribuicao.parceiro, self.parceiro)
        self.assertContains(self.client.get(reverse('detalhe_contribuicao', args=[contribuicao.pk])), 'R$ 500,00')

    def test_admin_cria_contribuicao_de_doador_sem_parceiro(self):
        resposta = self.client.post(reverse('criar_contribuicao'), dados_contribuicao(
            parceiro='', doador_nome='Doador Avulso', valor='75,50',
        ))
        contribuicao = Contribuicao.objects.get()
        self.assertRedirects(resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]))
        self.assertIsNone(contribuicao.parceiro)
        self.assertEqual(contribuicao.doador_nome, 'Doador Avulso')
        self.assertEqual(contribuicao.valor, Decimal('75.50'))

    def test_admin_cria_e_edita_despesa(self):
        projeto = Projeto.objects.create(nome='Projeto Despesa', status='ativo')
        resposta = self.client.post(reverse('criar_despesa'), dados_despesa(
            descricao='Compra de materiais', projeto=projeto.pk, categoria='material', valor='100,00',
        ))
        despesa = Despesa.objects.get()
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        self.assertEqual(despesa.criado_por, self.admin)
        self.assertEqual(despesa.valor, Decimal('100.00'))

        resposta = self.client.post(reverse('editar_despesa', args=[despesa.pk]), dados_despesa(
            descricao='Compra de materiais revisada', projeto=projeto.pk, categoria='servicos', valor='120,00',
        ))
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        despesa.refresh_from_db()
        self.assertEqual(despesa.descricao, 'Compra de materiais revisada')
        self.assertEqual(despesa.categoria, 'servicos')
        self.assertEqual(despesa.valor, Decimal('120.00'))

    def test_cancelar_contribuicao_preserva_registro_e_sai_dos_totais(self):
        contribuicao = criar_contribuicao(self.admin, valor='500.00')
        resposta = self.client.post(
            reverse('cancelar_contribuicao', args=[contribuicao.pk]),
            {'motivo': 'Cancelamento do teste'},
        )
        self.assertRedirects(resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]))
        contribuicao.refresh_from_db()
        self.assertEqual(contribuicao.status, 'cancelado')
        self.assertTrue(Contribuicao.objects.filter(pk=contribuicao.pk).exists())
        self.assertEqual(self.client.get(reverse('dashboard_financeiro')).context['total_recebido'], Decimal('0.00'))

    def test_cancelar_despesa_preserva_registro_e_sai_dos_totais(self):
        despesa = criar_despesa(self.admin, valor='100.00')
        resposta = self.client.post(
            reverse('cancelar_despesa', args=[despesa.pk]),
            {'motivo': 'Cancelamento do teste'},
        )
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        despesa.refresh_from_db()
        self.assertEqual(despesa.status, 'cancelado')
        self.assertTrue(Despesa.objects.filter(pk=despesa.pk).exists())
        self.assertEqual(self.client.get(reverse('dashboard_financeiro')).context['total_pago'], Decimal('0.00'))

    def test_desativar_e_reativar_projeto_preserva_registro(self):
        projeto = Projeto.objects.create(nome='Projeto Ativo', status='ativo')
        resposta = self.client.post(reverse('alternar_ativo_projeto', args=[projeto.pk]))
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))
        projeto.refresh_from_db()
        self.assertFalse(projeto.ativo)
        self.assertTrue(Projeto.objects.filter(pk=projeto.pk).exists())
        self.assertNotContains(self.client.get(reverse('lista_projetos')), 'Projeto Ativo')
        self.assertContains(self.client.get(reverse('lista_projetos'), {'ativo': 'inativos'}), 'Projeto Ativo')
        self.client.post(reverse('alternar_ativo_projeto', args=[projeto.pk]))
        projeto.refresh_from_db()
        self.assertTrue(projeto.ativo)

    def test_filtros_das_listas(self):
        projeto_a = Projeto.objects.create(nome='Projeto A', status='ativo')
        projeto_b = Projeto.objects.create(nome='Projeto B', status='ativo')
        parceiro_b = Parceiro.objects.create(nome='Parceiro B')
        criar_contribuicao(self.admin, parceiro=self.parceiro, projeto=projeto_a, valor='100.00', data='2026-01-10', status='recebido')
        criar_contribuicao(self.admin, parceiro=parceiro_b, projeto=projeto_b, valor='200.00', data='2026-02-10', status='previsto')
        criar_despesa(self.admin, projeto=projeto_a, valor='50.00', data='2026-01-15', categoria='material', status='pago')
        criar_despesa(self.admin, projeto=projeto_b, valor='80.00', data='2026-02-15', categoria='servicos', status='previsto')

        resposta = self.client.get(reverse('lista_contribuicoes'), {
            'data_inicio': '2026-01-01', 'data_fim': '2026-01-31',
            'projeto': projeto_a.pk, 'parceiro': self.parceiro.pk, 'status': 'recebido',
        })
        self.assertContains(resposta, 'R$ 100,00')
        self.assertNotContains(resposta, 'R$ 200,00')

        resposta = self.client.get(reverse('lista_despesas'), {
            'data_inicio': '2026-02-01', 'data_fim': '2026-02-28',
            'projeto': projeto_b.pk, 'categoria': 'servicos', 'status': 'previsto',
        })
        self.assertContains(resposta, 'R$ 80,00')
        self.assertNotContains(resposta, 'R$ 50,00')

    def test_paginacao_de_contribuicoes_preserva_filtros(self):
        for numero in range(16):
            criar_contribuicao(
                self.admin, parceiro=self.parceiro, projeto=None,
                doador_nome=f'Doador {numero}', valor='10.00',
                data='2026-01-10', status='recebido',
            )
        resposta = self.client.get(reverse('lista_contribuicoes'), {'status': 'recebido'})
        self.assertContains(resposta, 'status=recebido&amp;page=2')

    def test_paginacao_de_despesas_preserva_filtros(self):
        for numero in range(16):
            criar_despesa(
                self.admin, descricao=f'Despesa {numero}', projeto=None,
                valor='10.00', data='2026-01-10', categoria='material', status='pago',
            )
        resposta = self.client.get(reverse('lista_despesas'), {'categoria': 'material'})
        self.assertContains(resposta, 'categoria=material&amp;page=2')

    def test_criar_contribuicao_preseleciona_projeto_ativo(self):
        projeto = Projeto.objects.create(nome='Projeto Inicial', status='ativo')
        resposta = self.client.get(reverse('criar_contribuicao'), {'projeto': projeto.pk})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context['form']['projeto'].value(), projeto.pk)

    def test_criar_despesa_preseleciona_projeto_ativo(self):
        projeto = Projeto.objects.create(nome='Projeto Inicial Despesa', status='ativo')
        resposta = self.client.get(reverse('criar_despesa'), {'projeto': projeto.pk})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context['form']['projeto'].value(), projeto.pk)

    def test_projeto_inicial_invalido_ou_inativo_e_ignorado(self):
        inativo = Projeto.objects.create(
            nome='Projeto Inativo', status='ativo', ativo=False,
        )
        for rota in ['criar_contribuicao', 'criar_despesa']:
            for valor in ['abc', '999999', inativo.pk]:
                with self.subTest(rota=rota, valor=valor):
                    resposta = self.client.get(reverse(rota), {'projeto': valor})
                    self.assertEqual(resposta.status_code, 200)
                    self.assertIsNone(resposta.context['form']['projeto'].value())

    def test_post_prevalece_sobre_projeto_da_query_string(self):
        projeto_query = Projeto.objects.create(nome='Projeto da URL', status='ativo')
        projeto_post = Projeto.objects.create(nome='Projeto do POST', status='ativo')

        resposta = self.client.post(
            reverse('criar_contribuicao') + f'?projeto={projeto_query.pk}',
            dados_contribuicao(projeto=projeto_post.pk),
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(Contribuicao.objects.get().projeto, projeto_post)

        resposta = self.client.post(
            reverse('criar_despesa') + f'?projeto={projeto_query.pk}',
            dados_despesa(projeto=projeto_post.pk),
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(Despesa.objects.get().projeto, projeto_post)

    def test_detalhe_do_parceiro_lista_contribuicoes(self):
        projeto = Projeto.objects.create(nome='Projeto do Parceiro', status='ativo')
        criar_contribuicao(self.admin, parceiro=self.parceiro, doador_nome='', projeto=projeto, valor='321.00')
        resposta = self.client.get(reverse('detalhe_parceiro', args=[self.parceiro.pk]))
        self.assertContains(resposta, 'R$ 321,00')
        self.assertContains(resposta, 'Projeto do Parceiro')


class EdicaoDeCanceladosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_edit_cancelado', perfil='admin')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_get_edicao_de_contribuicao_cancelada_e_bloqueado(self):
        contribuicao = criar_contribuicao(self.admin, status='cancelado')

        resposta = self.client.get(
            reverse('editar_contribuicao', args=[contribuicao.pk]), follow=True,
        )

        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )
        self.assertContains(resposta, 'Contribuições canceladas não podem ser editadas.')
        contribuicao.refresh_from_db()
        self.assertEqual(contribuicao.status, 'cancelado')
        self.assertEqual(contribuicao.valor, Decimal('500.00'))
        self.assertFalse(LogAuditoria.objects.exists())

    def test_post_edicao_de_contribuicao_cancelada_preserva_dados(self):
        contribuicao = criar_contribuicao(self.admin, status='cancelado')

        resposta = self.client.post(
            reverse('editar_contribuicao', args=[contribuicao.pk]),
            dados_contribuicao(
                doador_nome='Doador Alterado', valor='999.00', status='recebido',
            ),
            follow=True,
        )

        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )
        self.assertContains(resposta, 'Contribuições canceladas não podem ser editadas.')
        contribuicao.refresh_from_db()
        self.assertEqual(contribuicao.doador_nome, 'Doador Teste')
        self.assertEqual(contribuicao.valor, Decimal('500.00'))
        self.assertEqual(contribuicao.status, 'cancelado')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_get_edicao_de_despesa_cancelada_e_bloqueado(self):
        despesa = criar_despesa(self.admin, status='cancelado')

        resposta = self.client.get(
            reverse('editar_despesa', args=[despesa.pk]), follow=True,
        )

        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        self.assertContains(resposta, 'Despesas canceladas não podem ser editadas.')
        despesa.refresh_from_db()
        self.assertEqual(despesa.status, 'cancelado')
        self.assertEqual(despesa.valor, Decimal('100.00'))
        self.assertFalse(LogAuditoria.objects.exists())

    def test_post_edicao_de_despesa_cancelada_preserva_dados(self):
        despesa = criar_despesa(self.admin, status='cancelado')

        resposta = self.client.post(
            reverse('editar_despesa', args=[despesa.pk]),
            dados_despesa(
                descricao='Despesa Alterada', valor='999.00', status='pago',
            ),
            follow=True,
        )

        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        self.assertContains(resposta, 'Despesas canceladas não podem ser editadas.')
        despesa.refresh_from_db()
        self.assertEqual(despesa.descricao, 'Despesa Teste')
        self.assertEqual(despesa.valor, Decimal('100.00'))
        self.assertEqual(despesa.status, 'cancelado')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_links_de_edicao_somem_para_contribuicao_cancelada(self):
        contribuicao = criar_contribuicao(self.admin, status='cancelado')
        url_edicao = reverse('editar_contribuicao', args=[contribuicao.pk])

        self.assertNotContains(
            self.client.get(reverse('detalhe_contribuicao', args=[contribuicao.pk])),
            url_edicao,
        )
        self.assertNotContains(self.client.get(reverse('lista_contribuicoes')), url_edicao)

    def test_links_de_edicao_somem_para_despesa_cancelada(self):
        despesa = criar_despesa(self.admin, status='cancelado')
        url_edicao = reverse('editar_despesa', args=[despesa.pk])

        self.assertNotContains(
            self.client.get(reverse('detalhe_despesa', args=[despesa.pk])),
            url_edicao,
        )
        self.assertNotContains(self.client.get(reverse('lista_despesas')), url_edicao)


class RestricoesDeBancoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_restricoes', perfil='admin')

    def test_contribuicao_com_valor_nao_positivo_falha_no_banco(self):
        for valor in ['0.00', '-0.01']:
            with (
                self.subTest(valor=valor),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                criar_contribuicao(self.admin, valor=valor)

    def test_despesa_com_valor_nao_positivo_falha_no_banco(self):
        for valor in ['0.00', '-0.01']:
            with (
                self.subTest(valor=valor),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                criar_despesa(self.admin, valor=valor)

    def test_save_de_contribuicao_com_valor_invalido_falha_no_banco(self):
        contribuicao = criar_contribuicao(self.admin)
        contribuicao.valor = Decimal('0.00')

        with self.assertRaises(IntegrityError), transaction.atomic():
            contribuicao.save(update_fields=['valor'])

    def test_save_de_despesa_com_valor_invalido_falha_no_banco(self):
        despesa = criar_despesa(self.admin)
        despesa.valor = Decimal('-1.00')

        with self.assertRaises(IntegrityError), transaction.atomic():
            despesa.save(update_fields=['valor'])

    def test_projeto_com_orcamento_negativo_falha_no_banco(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Projeto.objects.create(
                nome='Projeto Negativo', orcamento_previsto=Decimal('-0.01'),
            )

    def test_valores_validos_continuam_salvando(self):
        contribuicao = criar_contribuicao(self.admin, valor='0.01')
        despesa = criar_despesa(self.admin, valor='0.01')
        projeto_zero = Projeto.objects.create(
            nome='Projeto Orçamento Zero', orcamento_previsto=Decimal('0.00'),
        )
        projeto_nulo = Projeto.objects.create(nome='Projeto Sem Orçamento')

        self.assertEqual(contribuicao.valor, Decimal('0.01'))
        self.assertEqual(despesa.valor, Decimal('0.01'))
        self.assertEqual(projeto_zero.orcamento_previsto, Decimal('0.00'))
        self.assertIsNone(projeto_nulo.orcamento_previsto)


class AuditoriaFinanceiraTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_aud_financeiro', perfil='admin')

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

    def test_criacao_de_projeto_registra_autor_e_detalhes(self):
        resposta = self.client.post(
            reverse('criar_projeto'), dados_projeto(nome='Projeto Auditado'),
        )
        projeto = Projeto.objects.get(nome='Projeto Auditado')
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PROJETO_CRIADO,
            {
                'alvo_id': projeto.pk,
                'alvo_nome': 'Projeto Auditado',
                'status': 'ativo',
                'ativo': True,
            },
        )

    def test_edicao_de_projeto_registra_valores_anterior_e_novo(self):
        projeto = Projeto.objects.create(
            nome='Projeto Original',
            descricao='Projeto de teste',
            data_inicio=date(2026, 1, 1),
            data_fim=date(2026, 12, 31),
            orcamento_previsto=Decimal('10000.00'),
            status='ativo',
        )
        resposta = self.client.post(
            reverse('editar_projeto', args=[projeto.pk]),
            dados_projeto(nome='Projeto Editado', status='encerrado'),
        )
        self.assertRedirects(resposta, reverse('detalhe_projeto', args=[projeto.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PROJETO_EDITADO,
            {
                'alvo_id': projeto.pk,
                'alvo_nome': 'Projeto Editado',
                'status': 'encerrado',
                'ativo': True,
                'campos_alterados': {
                    'nome': {'anterior': 'Projeto Original', 'novo': 'Projeto Editado'},
                    'status': {'anterior': 'ativo', 'novo': 'encerrado'},
                },
            },
        )

    def test_criacao_de_contribuicao_registra_autor_e_detalhes(self):
        resposta = self.client.post(reverse('criar_contribuicao'), dados_contribuicao())
        contribuicao = Contribuicao.objects.get()
        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )
        self.assert_log(
            LogAuditoria.ACAO_CONTRIBUICAO_CRIADA,
            {
                'alvo_id': contribuicao.pk,
                'alvo_descricao': 'Doador Teste',
                'valor': '500.00',
                'status': 'recebido',
                'projeto_id': None,
            },
        )

    def test_edicao_de_contribuicao_registra_valores_anterior_e_novo(self):
        contribuicao = criar_contribuicao(self.admin)
        resposta = self.client.post(
            reverse('editar_contribuicao', args=[contribuicao.pk]),
            dados_contribuicao(
                doador_nome='Doador Editado', valor='650.00', status='previsto',
            ),
        )
        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )
        self.assert_log(
            LogAuditoria.ACAO_CONTRIBUICAO_EDITADA,
            {
                'alvo_id': contribuicao.pk,
                'alvo_descricao': 'Doador Editado',
                'valor': '650.00',
                'status': 'previsto',
                'projeto_id': None,
                'campos_alterados': {
                    'doador_nome': {'anterior': 'Doador Teste', 'novo': 'Doador Editado'},
                    'valor': {'anterior': '500.00', 'novo': '650.00'},
                    'status': {'anterior': 'recebido', 'novo': 'previsto'},
                },
            },
        )

    def test_criacao_de_despesa_registra_autor_e_detalhes(self):
        resposta = self.client.post(reverse('criar_despesa'), dados_despesa())
        despesa = Despesa.objects.get()
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        self.assert_log(
            LogAuditoria.ACAO_DESPESA_REGISTRADA,
            {
                'alvo_id': despesa.pk,
                'alvo_descricao': 'Despesa Teste',
                'valor': '100.00',
                'status': 'pago',
                'projeto_id': None,
            },
        )

    def test_edicao_de_despesa_registra_valores_anterior_e_novo(self):
        despesa = criar_despesa(self.admin)
        resposta = self.client.post(
            reverse('editar_despesa', args=[despesa.pk]),
            dados_despesa(
                descricao='Despesa Editada',
                categoria='servicos',
                valor='150.00',
                status='previsto',
            ),
        )
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        self.assert_log(
            LogAuditoria.ACAO_DESPESA_EDITADA,
            {
                'alvo_id': despesa.pk,
                'alvo_descricao': 'Despesa Editada',
                'valor': '150.00',
                'status': 'previsto',
                'projeto_id': None,
                'campos_alterados': {
                    'descricao': {'anterior': 'Despesa Teste', 'novo': 'Despesa Editada'},
                    'categoria': {'anterior': 'material', 'novo': 'servicos'},
                    'valor': {'anterior': '100.00', 'novo': '150.00'},
                    'status': {'anterior': 'pago', 'novo': 'previsto'},
                },
            },
        )

    def test_desativacao_e_reativacao_de_projeto_registram_logs(self):
        projeto = Projeto.objects.create(nome='Projeto Alternado', status='ativo')

        self.client.post(reverse('alternar_ativo_projeto', args=[projeto.pk]))
        self.assert_log(
            LogAuditoria.ACAO_PROJETO_DESATIVADO,
            {
                'alvo_id': projeto.pk,
                'alvo_nome': 'Projeto Alternado',
                'status': 'ativo',
                'ativo': False,
                'ativo_anterior': True,
            },
        )

        self.client.post(reverse('alternar_ativo_projeto', args=[projeto.pk]))
        self.assertEqual(LogAuditoria.objects.count(), 2)
        log = LogAuditoria.objects.order_by('-pk').first()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PROJETO_REATIVADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(
            log.detalhes,
            {
                'alvo_id': projeto.pk,
                'alvo_nome': 'Projeto Alternado',
                'status': 'ativo',
                'ativo': True,
                'ativo_anterior': False,
            },
        )

    def test_cancelamento_de_contribuicao_registra_motivo(self):
        contribuicao = criar_contribuicao(self.admin)
        resposta = self.client.post(
            reverse('cancelar_contribuicao', args=[contribuicao.pk]),
            {'motivo': '  Doador   desistiu  '},
        )
        self.assertRedirects(
            resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
        )
        self.assert_log(
            LogAuditoria.ACAO_CONTRIBUICAO_CANCELADA,
            {
                'alvo_id': contribuicao.pk,
                'alvo_descricao': 'Doador Teste',
                'valor': '500.00',
                'status': 'cancelado',
                'projeto_id': None,
                'status_anterior': 'recebido',
                'motivo': 'Doador desistiu',
            },
        )

    def test_cancelamento_de_despesa_registra_motivo(self):
        despesa = criar_despesa(self.admin)
        resposta = self.client.post(
            reverse('cancelar_despesa', args=[despesa.pk]),
            {'motivo': '  Nota fiscal cancelada  '},
        )
        self.assertRedirects(resposta, reverse('detalhe_despesa', args=[despesa.pk]))
        self.assert_log(
            LogAuditoria.ACAO_DESPESA_CANCELADA,
            {
                'alvo_id': despesa.pk,
                'alvo_descricao': 'Despesa Teste',
                'valor': '100.00',
                'status': 'cancelado',
                'projeto_id': None,
                'status_anterior': 'pago',
                'motivo': 'Nota fiscal cancelada',
            },
        )

    def test_cancelamento_repetido_de_contribuicao_nao_duplica_log(self):
        contribuicao = criar_contribuicao(self.admin)
        url = reverse('cancelar_contribuicao', args=[contribuicao.pk])
        self.client.post(url, {'motivo': 'Primeiro cancelamento'})
        resposta = self.client.post(url, {'motivo': 'Segundo cancelamento'}, follow=True)
        self.assertContains(resposta, 'já está cancelada')
        self.assertEqual(
            LogAuditoria.objects.filter(
                acao=LogAuditoria.ACAO_CONTRIBUICAO_CANCELADA,
            ).count(),
            1,
        )

    def test_cancelamento_repetido_de_despesa_nao_duplica_log(self):
        despesa = criar_despesa(self.admin)
        url = reverse('cancelar_despesa', args=[despesa.pk])
        self.client.post(url, {'motivo': 'Primeiro cancelamento'})
        resposta = self.client.post(url, {'motivo': 'Segundo cancelamento'}, follow=True)
        self.assertContains(resposta, 'já está cancelada')
        self.assertEqual(
            LogAuditoria.objects.filter(
                acao=LogAuditoria.ACAO_DESPESA_CANCELADA,
            ).count(),
            1,
        )

    def test_cancelamento_sem_justificativa_bloqueia_contribuicao(self):
        contribuicao = criar_contribuicao(self.admin)
        for dados in ({}, {'motivo': ''}, {'motivo': '   '}):
            with self.subTest(dados=dados):
                resposta = self.client.post(
                    reverse('cancelar_contribuicao', args=[contribuicao.pk]),
                    dados,
                    follow=True,
                )
                self.assertRedirects(
                    resposta, reverse('detalhe_contribuicao', args=[contribuicao.pk]),
                )
                self.assertContains(resposta, 'Informe a justificativa do cancelamento.')
                contribuicao.refresh_from_db()
                self.assertEqual(contribuicao.status, 'recebido')
                self.assertFalse(LogAuditoria.objects.exists())

    def test_cancelamento_sem_justificativa_bloqueia_despesa(self):
        despesa = criar_despesa(self.admin)
        for dados in ({}, {'motivo': ''}, {'motivo': '   '}):
            with self.subTest(dados=dados):
                resposta = self.client.post(
                    reverse('cancelar_despesa', args=[despesa.pk]),
                    dados,
                    follow=True,
                )
                self.assertRedirects(
                    resposta, reverse('detalhe_despesa', args=[despesa.pk]),
                )
                self.assertContains(resposta, 'Informe a justificativa do cancelamento.')
                despesa.refresh_from_db()
                self.assertEqual(despesa.status, 'pago')
                self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_criacao_de_projeto(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('criar_projeto'), dados_projeto(nome='Projeto Rollback'),
                    )
        self.assertFalse(Projeto.objects.filter(nome='Projeto Rollback').exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_edicao_de_projeto(self):
        projeto = Projeto.objects.create(nome='Projeto Original', status='ativo')
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('editar_projeto', args=[projeto.pk]),
                        dados_projeto(nome='Projeto Editado'),
                    )
        projeto.refresh_from_db()
        self.assertEqual(projeto.nome, 'Projeto Original')
        self.assertEqual(projeto.status, 'ativo')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_alternancia_de_projeto(self):
        projeto = Projeto.objects.create(nome='Projeto Alternado', status='ativo')
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('alternar_ativo_projeto', args=[projeto.pk]),
                    )
        projeto.refresh_from_db()
        self.assertTrue(projeto.ativo)
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_criacao_de_contribuicao(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('criar_contribuicao'), dados_contribuicao(),
                    )
        self.assertFalse(Contribuicao.objects.exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_edicao_de_contribuicao(self):
        contribuicao = criar_contribuicao(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('editar_contribuicao', args=[contribuicao.pk]),
                        dados_contribuicao(doador_nome='Doador Editado', valor='650.00'),
                    )
        contribuicao.refresh_from_db()
        self.assertEqual(contribuicao.doador_nome, 'Doador Teste')
        self.assertEqual(contribuicao.valor, Decimal('500.00'))
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_cancelamento_de_contribuicao(self):
        contribuicao = criar_contribuicao(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('cancelar_contribuicao', args=[contribuicao.pk]),
                        {'motivo': 'Motivo do rollback'},
                    )
        contribuicao.refresh_from_db()
        self.assertEqual(contribuicao.status, 'recebido')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_criacao_de_despesa(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('criar_despesa'), dados_despesa(),
                    )
        self.assertFalse(Despesa.objects.exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_edicao_de_despesa(self):
        despesa = criar_despesa(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('editar_despesa', args=[despesa.pk]),
                        dados_despesa(descricao='Despesa Editada', valor='150.00'),
                    )
        despesa.refresh_from_db()
        self.assertEqual(despesa.descricao, 'Despesa Teste')
        self.assertEqual(despesa.valor, Decimal('100.00'))
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_de_auditoria_reverte_cancelamento_de_despesa(self):
        despesa = criar_despesa(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('cancelar_despesa', args=[despesa.pk]),
                        {'motivo': 'Motivo do rollback'},
                    )
        despesa.refresh_from_db()
        self.assertEqual(despesa.status, 'pago')
        self.assertFalse(LogAuditoria.objects.exists())


class DetalheProjetoPaginacaoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_pagina_projeto', perfil='admin',
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def criar_projeto(self, nome='Projeto Paginado'):
        return Projeto.objects.create(nome=nome, status='ativo')

    def url(self, projeto):
        return reverse('detalhe_projeto', args=[projeto.pk])

    def test_contribuicoes_paginadas_em_dez(self):
        projeto = self.criar_projeto()
        for dia in range(1, 13):
            criar_contribuicao(
                self.admin, projeto=projeto, data=f'2026-01-{dia:02d}',
            )

        resposta = self.client.get(self.url(projeto))
        self.assertEqual(resposta.context['total_contribuicoes'], 12)
        self.assertEqual(len(resposta.context['page_contribuicoes']), 10)
        self.assertEqual(
            resposta.context['page_contribuicoes'][0].data, date(2026, 1, 12),
        )

        resposta = self.client.get(self.url(projeto), {'pagina_contribuicoes': 2})
        self.assertEqual(len(resposta.context['page_contribuicoes']), 2)
        self.assertEqual(
            resposta.context['page_contribuicoes'][1].data, date(2026, 1, 1),
        )

    def test_despesas_paginadas_em_dez(self):
        projeto = self.criar_projeto()
        for dia in range(1, 13):
            criar_despesa(
                self.admin, projeto=projeto, data=f'2026-01-{dia:02d}',
                descricao=f'Despesa {dia:02d}',
            )

        resposta = self.client.get(self.url(projeto))
        self.assertEqual(resposta.context['total_despesas'], 12)
        self.assertEqual(len(resposta.context['page_despesas']), 10)
        self.assertEqual(
            resposta.context['page_despesas'][0].data, date(2026, 1, 12),
        )

        resposta = self.client.get(self.url(projeto), {'pagina_despesas': 2})
        self.assertEqual(len(resposta.context['page_despesas']), 2)
        self.assertEqual(
            resposta.context['page_despesas'][1].data, date(2026, 1, 1),
        )

    def test_cancelados_aparecem_marcados_e_fora_dos_totais(self):
        projeto = self.criar_projeto()
        criar_contribuicao(
            self.admin, projeto=projeto, valor='100.00', status='recebido',
        )
        criar_contribuicao(
            self.admin, projeto=projeto, valor='300.00', status='previsto',
        )
        criar_contribuicao(
            self.admin, projeto=projeto, valor='500.00', status='cancelado',
            doador_nome='Contribuicao cancelada',
        )
        criar_despesa(
            self.admin, projeto=projeto, valor='40.00', status='pago',
        )
        criar_despesa(
            self.admin, projeto=projeto, valor='200.00', status='previsto',
        )
        criar_despesa(
            self.admin, projeto=projeto, valor='900.00', status='cancelado',
            descricao='Despesa cancelada',
        )

        resposta = self.client.get(self.url(projeto))
        self.assertEqual(resposta.context['recebido'], Decimal('100.00'))
        self.assertEqual(resposta.context['custo'], Decimal('40.00'))
        self.assertEqual(resposta.context['saldo'], Decimal('60.00'))
        self.assertContains(resposta, 'Cancelado', count=2)
        self.assertContains(resposta, 'table-secondary', count=2)
        self.assertContains(
            resposta,
            'Os totais consideram apenas contribuições recebidas e despesas pagas.',
        )

    def test_paginacao_cruzada_preserva_a_outra_lista(self):
        projeto = self.criar_projeto()
        for dia in range(1, 13):
            criar_contribuicao(
                self.admin, projeto=projeto, data=f'2026-01-{dia:02d}',
            )
            criar_despesa(
                self.admin, projeto=projeto, data=f'2026-01-{dia:02d}',
                descricao=f'Despesa {dia:02d}',
            )

        resposta = self.client.get(
            self.url(projeto), {'pagina_contribuicoes': 2},
        )
        self.assertContains(
            resposta, '?pagina_contribuicoes=2&amp;pagina_despesas=2',
        )

        resposta = self.client.get(self.url(projeto), {'pagina_despesas': 2})
        self.assertContains(
            resposta, '?pagina_despesas=2&amp;pagina_contribuicoes=2',
        )
