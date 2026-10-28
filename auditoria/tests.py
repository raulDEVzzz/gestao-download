import json
import shutil
import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin as django_admin
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from pacientes.models import Paciente, SolicitacaoVinculo
from usuarios.models import Usuario

from .models import LogAuditoria

IP = '10.20.30.40'
SENHA = 'SenhaAuditoria2026!'


class AuditoriaBaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_aud', password=SENHA, perfil='admin',
        )
        cls.master = Usuario.objects.create_user(
            username='master_aud', password=SENHA, perfil='master',
        )
        cls.profissional = Usuario.objects.create_user(
            username='prof_aud', password=SENHA, perfil='profissional',
        )
        cls.outro_profissional = Usuario.objects.create_user(
            username='outro_prof_aud', password=SENHA, perfil='profissional',
        )
        cls.recepcao = Usuario.objects.create_user(
            username='recepcao_aud', password=SENHA, perfil='recepcionista',
        )
        cls.paciente = Paciente.objects.create(
            nome='Paciente Auditoria', data_nascimento='2010-01-01', sexo='F',
        )
        cls.paciente.profissionais.add(cls.profissional)

    def get(self, url, data=None, ip=IP, **extra):
        return self.client.get(url, data or {}, REMOTE_ADDR=ip, **extra)

    def post(self, url, dados=None, ip=IP, **extra):
        return self.client.post(url, dados or {}, REMOTE_ADDR=ip, **extra)

    def registro(self):
        return LogAuditoria.objects.get()


class ProntuarioAuditoriaTests(AuditoriaBaseTests):
    def setUp(self):
        from prontuarios.models import Prontuario
        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='TEXTO_CLINICO_SIGILOSO',
        )

    def test_visualizacao_registra_usuario_paciente_e_ip(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('detalhe_prontuario', args=[self.prontuario.pk]))
        self.assertEqual(resposta.status_code, 200)
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(log.detalhes, {'prontuario_id': self.prontuario.pk})

    def test_falha_ao_gravar_log_nao_quebra_a_visualizacao(self):
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='WARNING'):
                resposta = self.get(reverse('detalhe_prontuario', args=[self.prontuario.pk]))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(LogAuditoria.objects.exists())


class RelatorioAuditoriaTests(AuditoriaBaseTests):
    def setUp(self):
        from prontuarios.models import Prontuario
        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='TEXTO_CLINICO_SIGILOSO',
            conduta='CONDUTA_SIGILOSA',
        )

    def test_relatorio_registra_somente_metadados_sem_texto_clinico(self):
        self.client.force_login(self.profissional)
        resposta = self.post(reverse('relatorios_prontuarios'), {
            'paciente': self.paciente.pk,
            'profissional': [self.profissional.pk],
            'inicio': '2026-01-01',
            'fim': '2026-12-31',
            'formato': 'pdf',
        })
        self.assertEqual(resposta.status_code, 200)
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_RELATORIO_GERADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(log.detalhes['formato'], 'pdf')
        self.assertEqual(log.detalhes['inicio'], '2026-01-01')
        self.assertEqual(log.detalhes['fim'], '2026-12-31')
        self.assertEqual(log.detalhes['profissionais'], [self.profissional.pk])
        detalhes = json.dumps(log.detalhes)
        self.assertNotIn('TEXTO_CLINICO_SIGILOSO', detalhes)
        self.assertNotIn('CONDUTA_SIGILOSA', detalhes)


class AnexoAuditoriaTests(AuditoriaBaseTests):
    def setUp(self):
        from prontuarios.models import AnexoProntuario, Prontuario
        self.media = tempfile.mkdtemp()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.media)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media, True)
        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='Evolução',
        )
        storage = AnexoProntuario._meta.get_field('arquivo').storage
        nome = storage.save('anexos/auditoria.pdf', ContentFile(b'%PDF-1.4\n%%EOF\n'))
        self.anexo = AnexoProntuario.objects.create(
            prontuario=self.prontuario,
            arquivo=nome,
            nome_original='auditoria.pdf',
            content_type='application/pdf',
            tamanho=14,
            enviado_por=self.profissional,
        )

    def test_download_registra_anexo_e_paciente(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('baixar_anexo', args=[self.prontuario.pk, self.anexo.pk]))
        self.assertEqual(resposta.status_code, 200)
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_ANEXO_BAIXADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(log.detalhes['anexo_id'], self.anexo.pk)


class VinculoAuditoriaTests(AuditoriaBaseTests):
    def test_solicitacao_de_vinculo_registra(self):
        paciente = Paciente.objects.create(
            nome='Paciente sem vínculo', data_nascimento='2011-01-01', sexo='M',
        )
        self.client.force_login(self.profissional)
        resposta = self.post(reverse('adicionar_meu_paciente', args=[paciente.pk]))
        self.assertRedirects(resposta, reverse('todos_pacientes'))
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_VINCULO_SOLICITADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, paciente)
        self.assertEqual(log.ip, IP)

    def test_aprovacao_registra_decisao(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente, profissional=self.outro_profissional,
        )
        self.client.force_login(self.admin)
        resposta = self.post(reverse('decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar']))
        self.assertRedirects(resposta, reverse('solicitacoes_vinculo'))
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_VINCULO_APROVADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(log.detalhes['solicitacao_id'], solicitacao.pk)

    def test_recusa_registra_decisao(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente, profissional=self.outro_profissional,
        )
        self.client.force_login(self.admin)
        self.post(reverse('decidir_solicitacao_vinculo', args=[solicitacao.pk, 'recusar']))
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_VINCULO_RECUSADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)


class LoginAuditoriaTests(AuditoriaBaseTests):
    def test_login_sucesso_registra(self):
        resposta = self.post(
            reverse('login'),
            {'username': self.profissional.username, 'password': SENHA},
        )
        self.assertRedirects(resposta, reverse('dashboard'))
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_LOGIN_SUCESSO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertIsNone(log.paciente)
        self.assertEqual(log.ip, IP)

    def test_login_falho_inexistente_registra_sem_senha(self):
        resposta = self.post(
            reverse('login'),
            {'username': '  UsuarioInexistente  ', 'password': 'SenhaSecreta123!'},
        )
        self.assertEqual(resposta.status_code, 200)
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_LOGIN_FALHA)
        self.assertIsNone(log.usuario)
        self.assertEqual(log.detalhes, {'username': 'usuarioinexistente'})
        self.assertEqual(log.ip, IP)
        self.assertNotIn('SenhaSecreta123!', json.dumps(log.detalhes))

    def test_login_falho_existente_associa_usuario(self):
        self.post(
            reverse('login'),
            {'username': self.profissional.username, 'password': 'errada'},
        )
        log = self.registro()
        self.assertEqual(log.acao, LogAuditoria.ACAO_LOGIN_FALHA)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.detalhes, {'username': self.profissional.username})

    def test_logout_registra(self):
        self.client.force_login(self.profissional)
        resposta = self.post(reverse('logout'))
        self.assertRedirects(resposta, reverse('login'))
        log = self.registro()
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_LOGOUT)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.ip, IP)


class ImutabilidadeAuditoriaTests(AuditoriaBaseTests):
    def test_log_nao_pode_ser_alterado_nem_excluido(self):
        log = LogAuditoria.objects.create(
            usuario=self.admin, paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        log.acao = LogAuditoria.ACAO_LOGOUT
        with self.assertRaises(ValueError):
            log.save()
        with self.assertRaises(ValueError):
            log.delete()
        self.assertTrue(LogAuditoria.objects.filter(pk=log.pk).exists())

    def test_admin_django_somente_leitura(self):
        model_admin = django_admin.site._registry[LogAuditoria]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))


class TelaAuditoriaTests(AuditoriaBaseTests):
    def test_profissional_e_recepcao_recebem_403(self):
        for usuario in (self.profissional, self.recepcao):
            with self.subTest(perfil=usuario.perfil):
                self.client.force_login(usuario)
                resposta = self.get(reverse('lista_auditoria'))
                self.assertEqual(resposta.status_code, 403)

    def test_admin_e_master_acessam(self):
        for usuario in (self.admin, self.master):
            with self.subTest(perfil=usuario.perfil):
                self.client.force_login(usuario)
                resposta = self.get(reverse('lista_auditoria'))
                self.assertEqual(resposta.status_code, 200)

    def test_lista_mais_recente_primeiro(self):
        antigo = LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        recente = LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGOUT, ip=IP,
        )
        LogAuditoria.objects.filter(pk=antigo.pk).update(
            criado_em=timezone.now() - timedelta(days=1),
        )
        self.client.force_login(self.admin)
        resposta = self.get(reverse('lista_auditoria'))
        self.assertEqual(
            [log.pk for log in resposta.context['page_obj']],
            [recente.pk, antigo.pk],
        )

    def test_filtros_por_usuario_acao_paciente_e_periodo(self):
        outro_paciente = Paciente.objects.create(
            nome='Outro Paciente', data_nascimento='2012-02-02', sexo='M',
        )
        alvo = LogAuditoria.objects.create(
            usuario=self.profissional, paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        outro = LogAuditoria.objects.create(
            usuario=self.recepcao, paciente=outro_paciente,
            acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        antigo = LogAuditoria.objects.create(
            usuario=self.profissional, paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        LogAuditoria.objects.filter(pk=antigo.pk).update(
            criado_em=timezone.now() - timedelta(days=10),
        )
        self.client.force_login(self.admin)

        resposta = self.get(reverse('lista_auditoria'), {'usuario': self.profissional.pk})
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [alvo.pk, antigo.pk])

        resposta = self.get(reverse('lista_auditoria'), {'acao': LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO})
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [alvo.pk, antigo.pk])

        resposta = self.get(reverse('lista_auditoria'), {'paciente': outro_paciente.pk})
        self.assertEqual(len(resposta.context['page_obj']), 1)

        resposta = self.get(reverse('lista_auditoria'), {
            'inicio': timezone.localdate().isoformat(),
        })
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [outro.pk, alvo.pk])

        resposta = self.get(reverse('lista_auditoria'), {
            'fim': (timezone.localdate() - timedelta(days=1)).isoformat(),
        })
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [antigo.pk])


class SessaoTests(SimpleTestCase):
    def test_timeout_configurado(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 1800)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
