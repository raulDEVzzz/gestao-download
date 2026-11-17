from unittest.mock import patch

from django.contrib import admin as django_admin
from django.test import TestCase
from django.urls import reverse

from pacientes.models import Paciente
from usuarios.models import Usuario

from .auditoria import registrar_versao
from .models import Prontuario, VersaoProntuario


class AuditoriaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_auditoria', perfil='admin')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_auditoria', perfil='recepcionista')
        cls.autor = Usuario.objects.create_user(username='autor_auditoria', perfil='profissional')
        cls.colega = Usuario.objects.create_user(username='colega_auditoria', perfil='profissional')
        cls.fora = Usuario.objects.create_user(username='fora_auditoria', perfil='profissional')
        cls.paciente = Paciente.objects.create(nome='Paciente auditoria', data_nascimento='2010-01-01', sexo='F')
        cls.paciente.profissionais.add(cls.autor, cls.colega)
        cls.registro = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.autor,
            data_consulta='2026-01-01', evolucao='EVOLUCAO_ORIGINAL',
        )

    def dados(self, evolucao='EVOLUCAO_ORIGINAL', motivo=''):
        return {
            'tipo_consulta': 'retorno',
            'data_consulta': '2026-01-01',
            'evolucao': evolucao,
            'motivo_alteracao': motivo,
        }

    def test_criacao_registra_versao_com_retrato(self):
        self.client.force_login(self.autor)
        response = self.client.post(
            reverse('criar_prontuario', args=[self.paciente.pk]),
            self.dados(evolucao='Nova evolucao'),
        )
        self.assertEqual(response.status_code, 302)
        prontuario = Prontuario.objects.get(evolucao='Nova evolucao')
        versao = prontuario.versoes.get()
        self.assertEqual(versao.acao, 'criacao')
        self.assertEqual(versao.alterado_por, self.autor)
        self.assertEqual(versao.dados_anteriores, {})
        self.assertEqual(versao.dados_novos['Evolução geral'], 'Nova evolucao')
        self.assertEqual(versao.dados_novos['Anexos'], [])

    def test_edicao_registra_antes_depois_e_historico_mostra_so_campos_alterados(self):
        self.client.force_login(self.autor)
        response = self.client.post(
            reverse('editar_prontuario', args=[self.registro.pk]),
            self.dados(evolucao='EVOLUCAO_NOVA', motivo='Correcao do texto'),
        )
        self.assertEqual(response.status_code, 302)
        versao = VersaoProntuario.objects.get(prontuario=self.registro)
        self.assertEqual(versao.acao, 'edicao')
        self.assertEqual(versao.motivo, 'Correcao do texto')
        self.assertEqual(versao.dados_anteriores['Evolução geral'], 'EVOLUCAO_ORIGINAL')
        self.assertEqual(versao.dados_novos['Evolução geral'], 'EVOLUCAO_NOVA')

        response = self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk]))
        edicao = next(item for item in response.context['historico'] if item['versao'].acao == 'edicao')
        self.assertEqual([alteracao['campo'] for alteracao in edicao['alteracoes']], ['Evolução geral'])
        self.assertEqual(edicao['alteracoes'][0]['antes'], 'EVOLUCAO_ORIGINAL')
        self.assertEqual(edicao['alteracoes'][0]['depois'], 'EVOLUCAO_NOVA')
        self.assertContains(response, 'Correcao do texto')
        self.assertContains(response, 'EVOLUCAO_NOVA')

    def test_edicao_sem_mudanca_nao_gera_versao(self):
        self.client.force_login(self.autor)
        response = self.client.post(
            reverse('editar_prontuario', args=[self.registro.pk]),
            self.dados(),
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(VersaoProntuario.objects.count(), 0)

    def test_versao_nao_pode_ser_alterada_nem_excluida(self):
        versao = registrar_versao(
            prontuario=self.registro, usuario=self.autor, acao='criacao',
        )
        versao.motivo = 'alteracao indevida'
        with self.assertRaises(ValueError):
            versao.save()
        with self.assertRaises(ValueError):
            versao.delete()

    def test_prontuario_nao_pode_ser_excluido(self):
        with self.assertRaises(ValueError):
            self.registro.delete()
        self.assertTrue(Prontuario.objects.filter(pk=self.registro.pk).exists())

    def test_queryset_de_prontuario_nao_permite_update_nem_delete_em_massa(self):
        with self.assertRaises(ValueError):
            Prontuario.objects.filter(pk=self.registro.pk).update(
                evolucao='ALTERACAO_INDEVIDA',
            )
        with self.assertRaises(ValueError):
            Prontuario.objects.filter(pk=self.registro.pk).delete()
        with self.assertRaises(ValueError):
            Prontuario.objects.all().delete()

        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_ORIGINAL')
        self.assertTrue(Prontuario.objects.filter(pk=self.registro.pk).exists())

    def test_queryset_de_versao_nao_permite_update_nem_delete_em_massa(self):
        versao = registrar_versao(
            prontuario=self.registro, usuario=self.autor, acao='criacao',
        )
        with self.assertRaises(ValueError):
            VersaoProntuario.objects.filter(pk=versao.pk).update(
                motivo='ALTERACAO_INDEVIDA',
            )
        with self.assertRaises(ValueError):
            VersaoProntuario.objects.filter(pk=versao.pk).delete()
        with self.assertRaises(ValueError):
            VersaoProntuario.objects.all().delete()

        versao.refresh_from_db()
        self.assertEqual(versao.motivo, '')
        self.assertTrue(VersaoProntuario.objects.filter(pk=versao.pk).exists())

    def test_queryset_permite_create_bulk_create_e_consultas(self):
        Prontuario.objects.bulk_create([
            Prontuario(
                paciente=self.paciente, profissional=self.autor,
                data_consulta='2026-01-02', evolucao='REGISTRO_EM_MASSA',
            ),
        ])
        versao = registrar_versao(
            prontuario=self.registro, usuario=self.autor, acao='criacao',
        )
        VersaoProntuario.objects.bulk_create([
            VersaoProntuario(
                prontuario=self.registro, acao='edicao', alterado_por=self.autor,
            ),
        ])
        self.assertEqual(Prontuario.objects.count(), 2)
        self.assertTrue(Prontuario.objects.filter(pk=self.registro.pk).exists())
        self.assertTrue(VersaoProntuario.objects.filter(pk=versao.pk).exists())
        self.assertEqual(VersaoProntuario.objects.count(), 2)

    def test_admin_django_somente_leitura(self):
        model_admin = django_admin.site._registry[Prontuario]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))

    def test_historico_nao_aparece_para_profissional_sem_vinculo(self):
        self.client.force_login(self.fora)
        self.assertEqual(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])).status_code, 404)


class PaginacaoHistoricoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.autor = Usuario.objects.create_user(
            username='autor_paginacao', perfil='profissional',
        )
        cls.paciente = Paciente.objects.create(
            nome='Paciente paginação', data_nascimento='2010-01-01', sexo='F',
        )
        cls.paciente.profissionais.add(cls.autor)
        cls.registro = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.autor,
            data_consulta='2026-01-01', evolucao='EVOLUCAO',
        )
        cls.versoes = [
            VersaoProntuario.objects.create(
                prontuario=cls.registro, acao='edicao',
                alterado_por=cls.autor, motivo=f'Versão {indice}',
            )
            for indice in range(15)
        ]

    def url(self):
        return reverse('detalhe_prontuario', args=[self.registro.pk])

    def test_primeira_pagina_mostra_dez_e_contagem_total(self):
        self.client.force_login(self.autor)
        resposta = self.client.get(self.url())
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            [item['versao'].pk for item in resposta.context['historico']],
            [versao.pk for versao in reversed(self.versoes)][:10],
        )
        self.assertEqual(resposta.context['page_versoes'].number, 1)
        self.assertEqual(resposta.context['total_versoes'], 15)
        self.assertContains(resposta, '15 versões')

    def test_segunda_pagina_mostra_cinco(self):
        self.client.force_login(self.autor)
        resposta = self.client.get(self.url(), {'pagina_versoes': 2})
        self.assertEqual(
            [item['versao'].pk for item in resposta.context['historico']],
            [versao.pk for versao in reversed(self.versoes)][10:],
        )
        self.assertEqual(resposta.context['page_versoes'].number, 2)

    def test_deep_link_abre_pagina_da_versao_antiga(self):
        antiga = self.versoes[0]
        self.client.force_login(self.autor)
        resposta = self.client.get(self.url(), {'versao': antiga.pk})
        self.assertEqual(resposta.context['page_versoes'].number, 2)
        self.assertIn(
            antiga.pk,
            [item['versao'].pk for item in resposta.context['historico']],
        )
        self.assertContains(resposta, f'id="versao-{antiga.pk}"')

    def test_diff_calculado_somente_para_pagina_atual(self):
        self.client.force_login(self.autor)
        with patch('prontuarios.views._alteracoes', return_value=[]) as alteracoes:
            resposta = self.client.get(self.url())
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(alteracoes.call_count, 10)
