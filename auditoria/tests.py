import json
import shutil
import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin as django_admin
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from pacientes.models import Paciente, SolicitacaoVinculo
from prontuarios.models import AnexoProntuario, Prontuario, VersaoProntuario
from usuarios.models import Usuario

from .models import LogAuditoria
from .services import FalhaAuditoriaObrigatoria, registrar

IP = '10.20.30.40'
SENHA = 'SenhaAuditoria2026!'


def criar_log_com_data(criado_em, **kwargs):
    """Cria um log com ``criado_em`` controlado, sem burlar a imutabilidade."""
    with patch('django.utils.timezone.now', return_value=criado_em):
        return LogAuditoria.objects.create(**kwargs)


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


class FalhaRegistroAuditoriaTests(AuditoriaBaseTests):
    def test_falha_obrigatoria_propaga_e_registra_erro_sem_detalhes_sensiveis(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR') as logs:
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    registrar(
                        None,
                        LogAuditoria.ACAO_PRONTUARIO_CRIADO,
                        usuario=self.profissional,
                        paciente=self.paciente,
                        detalhes={'conteudo_sensivel': 'NAO_DEVE_APARECER'},
                    )
        self.assertFalse(LogAuditoria.objects.exists())
        texto = '\n'.join(logs.output)
        self.assertIn('prontuario_criado', texto)
        self.assertIn(str(self.profissional.pk), texto)
        self.assertIn(str(self.paciente.pk), texto)
        self.assertIn('obrigatorio=True', texto)
        self.assertNotIn('NAO_DEVE_APARECER', texto)

    def test_falha_opcional_retorna_none_e_registra_erro(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR') as logs:
                resultado = registrar(
                    None,
                    LogAuditoria.ACAO_LOGIN_FALHA,
                    usuario=self.profissional,
                    obrigatorio=False,
                )
        self.assertIsNone(resultado)
        self.assertFalse(LogAuditoria.objects.exists())
        self.assertIn('obrigatorio=False', '\n'.join(logs.output))

    def test_registro_bem_sucedido_continua_funcionando(self):
        log = registrar(
            None, LogAuditoria.ACAO_LOGIN_SUCESSO, usuario=self.profissional,
        )
        self.assertIsNotNone(log)
        self.assertEqual(LogAuditoria.objects.count(), 1)
        self.assertEqual(log.acao, LogAuditoria.ACAO_LOGIN_SUCESSO)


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
            with self.assertLogs('auditoria.services', level='ERROR') as logs:
                resposta = self.get(reverse('detalhe_prontuario', args=[self.prontuario.pk]))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(LogAuditoria.objects.exists())
        self.assertIn('prontuario_visualizado', '\n'.join(logs.output))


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

    def test_falha_de_auditoria_bloqueia_relatorio(self):
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.post(reverse('relatorios_prontuarios'), {
                        'paciente': self.paciente.pk,
                        'profissional': [self.profissional.pk],
                        'formato': 'pdf',
                    })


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

    def test_falha_de_auditoria_bloqueia_download(self):
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.get(reverse('baixar_anexo', args=[self.prontuario.pk, self.anexo.pk]))


class EscritaProntuarioAuditoriaTests(AuditoriaBaseTests):
    def setUp(self):
        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='EVOLUCAO_ORIGINAL',
            queixa_principal='QUEIXA_CLINICA_SECRETA',
            conduta='CONDUTA_CLINICA_SECRETA',
        )

    def dados(self, evolucao='EVOLUCAO_ORIGINAL', motivo=''):
        return {
            'tipo_consulta': 'retorno',
            'data_consulta': '2026-01-01',
            'evolucao': evolucao,
            'queixa_principal': 'QUEIXA_CLINICA_SECRETA',
            'conduta': 'CONDUTA_CLINICA_SECRETA',
            'motivo_alteracao': motivo,
        }

    def test_criacao_registra_exatamente_um_log_com_metadados(self):
        self.client.force_login(self.profissional)
        resposta = self.post(
            reverse('criar_prontuario', args=[self.paciente.pk]),
            self.dados('EVOLUCAO_CLINICA_SECRETA'),
        )
        self.assertRedirects(resposta, reverse('detalhe_paciente', args=[self.paciente.pk]))
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = self.registro()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PRONTUARIO_CRIADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(
            set(log.detalhes),
            {'prontuario_id', 'versao_id'},
        )
        versao = VersaoProntuario.objects.get(prontuario_id=log.detalhes['prontuario_id'])
        self.assertEqual(log.detalhes['versao_id'], versao.pk)
        detalhes = json.dumps(log.detalhes)
        self.assertNotIn('EVOLUCAO_CLINICA_SECRETA', detalhes)
        self.assertNotIn('QUEIXA_CLINICA_SECRETA', detalhes)
        self.assertNotIn('CONDUTA_CLINICA_SECRETA', detalhes)

    def test_edicao_com_mudanca_registra_campos_sem_valores_nem_motivo(self):
        self.client.force_login(self.profissional)
        resposta = self.post(
            reverse('editar_prontuario', args=[self.prontuario.pk]),
            self.dados('EVOLUCAO_CLINICA_NOVA', 'MOTIVO_COM_DADO_CLINICO'),
        )
        self.assertRedirects(resposta, reverse('detalhe_prontuario', args=[self.prontuario.pk]), fetch_redirect_response=False)
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = self.registro()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PRONTUARIO_EDITADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(
            set(log.detalhes),
            {'prontuario_id', 'versao_id', 'campos_alterados'},
        )
        self.assertEqual(log.detalhes['campos_alterados'], ['Evolução geral'])
        versao = VersaoProntuario.objects.get(prontuario_id=log.detalhes['prontuario_id'])
        self.assertEqual(log.detalhes['versao_id'], versao.pk)
        detalhes = json.dumps(log.detalhes)
        self.assertNotIn('EVOLUCAO_CLINICA_NOVA', detalhes)
        self.assertNotIn('EVOLUCAO_ORIGINAL', detalhes)
        self.assertNotIn('MOTIVO_COM_DADO_CLINICO', detalhes)

    def test_edicao_sem_mudanca_nao_registra_log(self):
        self.client.force_login(self.profissional)
        resposta = self.post(
            reverse('editar_prontuario', args=[self.prontuario.pk]),
            self.dados(),
        )
        self.assertRedirects(resposta, reverse('detalhe_prontuario', args=[self.prontuario.pk]), fetch_redirect_response=False)
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_ao_gravar_log_reverte_criacao(self):
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.post(
                        reverse('criar_prontuario', args=[self.paciente.pk]),
                        self.dados('EVOLUCAO_CLINICA_SECRETA'),
                    )
        self.assertFalse(Prontuario.objects.filter(evolucao='EVOLUCAO_CLINICA_SECRETA').exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_ao_gravar_log_reverte_edicao(self):
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.post(
                        reverse('editar_prontuario', args=[self.prontuario.pk]),
                        self.dados('EVOLUCAO_CLINICA_NOVA', 'MOTIVO'),
                    )
        self.prontuario.refresh_from_db()
        self.assertEqual(self.prontuario.evolucao, 'EVOLUCAO_ORIGINAL')
        self.assertFalse(LogAuditoria.objects.exists())


class EscritaAnexosAuditoriaTests(AuditoriaBaseTests):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.media)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media, True)
        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='EVOLUCAO_ORIGINAL',
        )

    def test_upload_registra_exatamente_um_log_com_metadados(self):
        self.client.force_login(self.profissional)
        resposta = self.post(reverse('upload_anexo', args=[self.prontuario.pk]), {
            'arquivo': SimpleUploadedFile('laudo.pdf', b'%PDF-1.4\n%%EOF\n', content_type='application/pdf'),
            'motivo': 'MOTIVO_COM_DADO_CLINICO',
        })
        self.assertRedirects(resposta, reverse('detalhe_prontuario', args=[self.prontuario.pk]), fetch_redirect_response=False)
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = self.registro()
        self.assertEqual(log.acao, LogAuditoria.ACAO_ANEXO_ADICIONADO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        anexo = AnexoProntuario.objects.get()
        self.assertEqual(
            log.detalhes,
            {
                'prontuario_id': self.prontuario.pk,
                'versao_id': VersaoProntuario.objects.get().pk,
                'anexo_id': anexo.pk,
                'nome_original': 'laudo.pdf',
            },
        )
        self.assertNotIn('MOTIVO_COM_DADO_CLINICO', json.dumps(log.detalhes))

    def test_remocao_registra_exatamente_um_log_com_metadados(self):
        storage = AnexoProntuario._meta.get_field('arquivo').storage
        nome = storage.save('anexos/remover.pdf', ContentFile(b'%PDF-1.4\n%%EOF\n'))
        anexo = AnexoProntuario.objects.create(
            prontuario=self.prontuario,
            arquivo=nome,
            nome_original='remover.pdf',
            content_type='application/pdf',
            tamanho=14,
            enviado_por=self.profissional,
        )
        self.client.force_login(self.profissional)
        resposta = self.post(
            reverse('remover_anexo', args=[self.prontuario.pk, anexo.pk]),
            {'motivo': 'MOTIVO_COM_DADO_CLINICO'},
        )
        self.assertRedirects(resposta, reverse('detalhe_prontuario', args=[self.prontuario.pk]), fetch_redirect_response=False)
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = self.registro()
        self.assertEqual(log.acao, LogAuditoria.ACAO_ANEXO_REMOVIDO)
        self.assertEqual(log.usuario, self.profissional)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.ip, IP)
        self.assertEqual(
            log.detalhes,
            {
                'prontuario_id': self.prontuario.pk,
                'versao_id': VersaoProntuario.objects.get(acao='anexo_removido').pk,
                'anexo_id': anexo.pk,
                'nome_original': 'remover.pdf',
            },
        )
        self.assertNotIn('MOTIVO_COM_DADO_CLINICO', json.dumps(log.detalhes))

    def test_falha_ao_gravar_log_reverte_remocao(self):
        storage = AnexoProntuario._meta.get_field('arquivo').storage
        nome = storage.save('anexos/reverter.pdf', ContentFile(b'%PDF-1.4\n%%EOF\n'))
        anexo = AnexoProntuario.objects.create(
            prontuario=self.prontuario,
            arquivo=nome,
            nome_original='reverter.pdf',
            content_type='application/pdf',
            tamanho=14,
            enviado_por=self.profissional,
        )
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.post(
                        reverse('remover_anexo', args=[self.prontuario.pk, anexo.pk]),
                        {'motivo': 'MOTIVO'},
                    )
        anexo.refresh_from_db()
        self.assertTrue(anexo.ativo)
        self.assertIsNone(anexo.removido_em)
        self.assertFalse(LogAuditoria.objects.exists())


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

    def test_falha_ao_gravar_log_reverte_aprovacao(self):
        solicitacao = SolicitacaoVinculo.objects.create(
            paciente=self.paciente, profissional=self.outro_profissional,
        )
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.post(
                        reverse('decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar']),
                    )
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, SolicitacaoVinculo.PENDENTE)
        self.assertFalse(
            self.paciente.profissionais.filter(pk=self.outro_profissional.pk).exists()
        )
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_ao_gravar_log_reverte_solicitacao(self):
        paciente = Paciente.objects.create(
            nome='Paciente sem vínculo', data_nascimento='2011-01-01', sexo='M',
        )
        self.client.force_login(self.profissional)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.post(reverse('adicionar_meu_paciente', args=[paciente.pk]))
        self.assertFalse(
            SolicitacaoVinculo.objects.filter(
                paciente=paciente, profissional=self.profissional,
            ).exists()
        )
        self.assertFalse(LogAuditoria.objects.exists())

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

    def test_falha_na_auditoria_nao_impede_login(self):
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR') as logs:
                resposta = self.post(
                    reverse('login'),
                    {'username': self.profissional.username, 'password': SENHA},
                )
        self.assertRedirects(resposta, reverse('dashboard'))
        self.assertFalse(LogAuditoria.objects.exists())
        self.assertIn('login_sucesso', '\n'.join(logs.output))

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

    def test_queryset_nao_permite_update_nem_delete_em_massa(self):
        log = LogAuditoria.objects.create(
            usuario=self.admin, paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        with self.assertRaises(ValueError):
            LogAuditoria.objects.filter(pk=log.pk).update(
                acao=LogAuditoria.ACAO_LOGOUT,
            )
        with self.assertRaises(ValueError):
            LogAuditoria.objects.bulk_update([log], ['acao'])
        with self.assertRaises(ValueError):
            LogAuditoria.objects.filter(pk=log.pk).delete()
        with self.assertRaises(ValueError):
            LogAuditoria.objects.all().delete()

        log.refresh_from_db()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO)
        self.assertTrue(LogAuditoria.objects.filter(pk=log.pk).exists())

    def test_queryset_permite_create_bulk_create_e_consultas(self):
        LogAuditoria.objects.bulk_create([
            LogAuditoria(
                usuario=self.admin, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
            ),
            LogAuditoria(
                usuario=self.admin, acao=LogAuditoria.ACAO_LOGOUT, ip=IP,
            ),
        ])
        self.assertEqual(LogAuditoria.objects.count(), 2)
        self.assertTrue(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_LOGIN_SUCESSO).exists()
        )

    def test_registro_guarda_identificador_e_nome(self):
        log = LogAuditoria.objects.create(
            usuario=self.profissional, paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        self.assertEqual(log.usuario_identificador, self.profissional.username)
        self.assertEqual(log.usuario_nome, self.profissional.nome_completo)
        self.assertEqual(log.paciente_identificador, str(self.paciente.pk))
        self.assertEqual(log.paciente_nome, self.paciente.nome)

    def test_admin_django_somente_leitura(self):
        model_admin = django_admin.site._registry[LogAuditoria]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))


class ExclusaoComLogsAuditoriaTests(AuditoriaBaseTests):
    def test_excluir_usuario_preserva_log_com_identificador_e_nome(self):
        usuario = Usuario.objects.create_user(
            username='usuario_removido', password=SENHA, perfil='profissional',
            first_name='Ana', last_name='Souza',
        )
        log = LogAuditoria.objects.create(
            usuario=usuario, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        log_pk = log.pk
        usuario.delete()

        log.refresh_from_db()
        self.assertIsNone(log.usuario_id)
        self.assertEqual(log.usuario_identificador, 'usuario_removido')
        self.assertEqual(log.usuario_nome, 'Ana Souza')
        self.assertTrue(LogAuditoria.objects.filter(pk=log_pk).exists())

    def test_excluir_paciente_preserva_log_com_identificador_e_nome(self):
        paciente = Paciente.objects.create(
            nome='Paciente Removido', data_nascimento='2010-01-01', sexo='F',
        )
        paciente_pk = paciente.pk
        log = LogAuditoria.objects.create(
            usuario=self.admin, paciente=paciente,
            acao=LogAuditoria.ACAO_PACIENTE_ARQUIVADO, ip=IP,
        )
        log_pk = log.pk
        paciente.delete()

        log.refresh_from_db()
        self.assertIsNone(log.paciente_id)
        self.assertEqual(log.paciente_identificador, str(paciente_pk))
        self.assertEqual(log.paciente_nome, 'Paciente Removido')
        self.assertTrue(LogAuditoria.objects.filter(pk=log_pk).exists())

    def test_exclusao_em_massa_de_usuario_nao_e_bloqueada_pela_imutabilidade(self):
        usuario = Usuario.objects.create_user(
            username='usuario_removido_em_massa', password=SENHA,
            perfil='profissional',
        )
        log = LogAuditoria.objects.create(
            usuario=usuario, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        Usuario.objects.filter(pk=usuario.pk).delete()

        log.refresh_from_db()
        self.assertIsNone(log.usuario_id)
        self.assertEqual(log.usuario_identificador, 'usuario_removido_em_massa')
        self.assertTrue(LogAuditoria.objects.filter(pk=log.pk).exists())

    def test_exclusao_em_massa_de_paciente_nao_e_bloqueada_pela_imutabilidade(self):
        paciente = Paciente.objects.create(
            nome='Paciente Removido em Massa', data_nascimento='2010-01-01', sexo='F',
        )
        log = LogAuditoria.objects.create(
            usuario=self.admin, paciente=paciente,
            acao=LogAuditoria.ACAO_PACIENTE_ARQUIVADO, ip=IP,
        )
        Paciente.objects.filter(pk=paciente.pk).delete()

        log.refresh_from_db()
        self.assertIsNone(log.paciente_id)
        self.assertEqual(log.paciente_nome, 'Paciente Removido em Massa')
        self.assertTrue(LogAuditoria.objects.filter(pk=log.pk).exists())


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

    def test_filtra_novas_acoes_de_escrita_do_prontuario(self):
        acoes = [
            LogAuditoria.ACAO_PRONTUARIO_CRIADO,
            LogAuditoria.ACAO_PRONTUARIO_EDITADO,
            LogAuditoria.ACAO_ANEXO_ADICIONADO,
            LogAuditoria.ACAO_ANEXO_REMOVIDO,
        ]
        for acao in acoes:
            LogAuditoria.objects.create(
                usuario=self.admin, paciente=self.paciente, acao=acao, ip=IP,
            )
        self.client.force_login(self.admin)
        rotulos = dict(LogAuditoria.ACAO_CHOICES)
        for acao in acoes:
            resposta = self.get(reverse('lista_auditoria'), {'acao': acao})
            self.assertEqual([log.acao for log in resposta.context['page_obj']], [acao])
            self.assertContains(resposta, rotulos[acao])

    def test_linha_com_prontuario_aponta_para_o_detalhe(self):
        prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='EVOLUCAO',
        )
        versao = VersaoProntuario.objects.create(
            prontuario=prontuario,
            acao='criacao',
            alterado_por=self.profissional,
        )
        LogAuditoria.objects.create(
            usuario=self.admin,
            paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_CRIADO,
            detalhes={'prontuario_id': prontuario.pk, 'versao_id': versao.pk},
            ip=IP,
        )
        LogAuditoria.objects.create(
            usuario=self.admin,
            acao=LogAuditoria.ACAO_LOGIN_SUCESSO,
            ip=IP,
        )
        self.client.force_login(self.admin)
        resposta = self.get(reverse('lista_auditoria'))
        self.assertContains(
            resposta,
            f"{reverse('detalhe_prontuario', args=[prontuario.pk])}"
            f"?versao={versao.pk}#versao-{versao.pk}",
            count=1,
        )

    def test_link_da_auditoria_abre_pagina_da_versao_antiga(self):
        prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data_consulta='2026-01-01',
            evolucao='EVOLUCAO PAGINADA',
        )
        versoes = [
            VersaoProntuario.objects.create(
                prontuario=prontuario, acao='edicao',
                alterado_por=self.profissional,
            )
            for _ in range(15)
        ]
        antiga = versoes[0]
        LogAuditoria.objects.create(
            usuario=self.admin,
            paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_EDITADO,
            detalhes={'prontuario_id': prontuario.pk, 'versao_id': antiga.pk},
            ip=IP,
        )
        self.client.force_login(self.admin)

        lista = self.get(reverse('lista_auditoria'))
        link = (
            f"{reverse('detalhe_prontuario', args=[prontuario.pk])}"
            f"?versao={antiga.pk}#versao-{antiga.pk}"
        )
        self.assertContains(lista, link, count=1)

        detalhe = self.get(
            reverse('detalhe_prontuario', args=[prontuario.pk]),
            {'versao': antiga.pk},
        )
        self.assertEqual(detalhe.context['page_versoes'].number, 2)
        self.assertContains(detalhe, f'id="versao-{antiga.pk}"')

    def test_lista_mais_recente_primeiro(self):
        antigo = criar_log_com_data(
            timezone.now() - timedelta(days=1),
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        recente = LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGOUT, ip=IP,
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
        antigo = criar_log_com_data(
            timezone.now() - timedelta(days=10),
            usuario=self.profissional, paciente=self.paciente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        self.client.force_login(self.admin)

        resposta = self.get(reverse('lista_auditoria'), {'usuario': self.profissional.pk})
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [alvo.pk, antigo.pk])

        resposta = self.get(reverse('lista_auditoria'), {'acao': LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO})
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [alvo.pk, antigo.pk])

        resposta = self.get(reverse('lista_auditoria'), {'paciente': outro_paciente.pk})
        self.assertEqual(len(resposta.context['page_obj']), 1)

        resposta = self.get(reverse('lista_auditoria'), {'paciente': 'Outro Pac'})
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [outro.pk])

        resposta = self.get(reverse('lista_auditoria'), {
            'inicio': timezone.localdate().isoformat(),
        })
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [outro.pk, alvo.pk])

        resposta = self.get(reverse('lista_auditoria'), {
            'fim': (timezone.localdate() - timedelta(days=1)).isoformat(),
        })
        self.assertEqual([log.pk for log in resposta.context['page_obj']], [antigo.pk])

    def test_filtro_por_id_e_nome_de_paciente_excluido_encontra_log(self):
        existente = Paciente.objects.create(
            nome='Paciente Existente Filtro', data_nascimento='2012-01-01', sexo='F',
        )
        removido = Paciente.objects.create(
            nome='Paciente Removido Filtro', data_nascimento='2013-01-01', sexo='M',
        )
        log_existente = LogAuditoria.objects.create(
            usuario=self.admin, paciente=existente,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        log_removido = LogAuditoria.objects.create(
            usuario=self.admin, paciente=removido,
            acao=LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO, ip=IP,
        )
        removido_pk = removido.pk
        removido.delete()
        self.client.force_login(self.admin)

        resposta = self.get(reverse('lista_auditoria'), {'paciente': removido_pk})
        self.assertEqual(
            [log.pk for log in resposta.context['page_obj']], [log_removido.pk],
        )

        resposta = self.get(
            reverse('lista_auditoria'), {'paciente': 'Removido Filtro'},
        )
        self.assertEqual(
            [log.pk for log in resposta.context['page_obj']], [log_removido.pk],
        )

        resposta = self.get(
            reverse('lista_auditoria'), {'paciente': 'Existente Filtro'},
        )
        self.assertEqual(
            [log.pk for log in resposta.context['page_obj']], [log_existente.pk],
        )

    def test_filtro_por_username_de_usuario_excluido_encontra_log(self):
        removido = Usuario.objects.create_user(
            username='usuario_removido_filtro', password=SENHA,
            perfil='profissional', first_name='Usuário', last_name='Removido',
        )
        log_removido = LogAuditoria.objects.create(
            usuario=removido, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        log_existente = LogAuditoria.objects.create(
            usuario=self.profissional, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        removido_pk = removido.pk
        removido.delete()
        self.client.force_login(self.admin)

        resposta = self.get(
            reverse('lista_auditoria'),
            {'usuario': 'usuario_removido_filtro'},
        )
        self.assertEqual(
            [log.pk for log in resposta.context['page_obj']], [log_removido.pk],
        )

        resposta = self.get(
            reverse('lista_auditoria'), {'usuario': self.profissional.username},
        )
        self.assertEqual(
            [log.pk for log in resposta.context['page_obj']], [log_existente.pk],
        )

        # O snapshot guarda o username, não o PK; o select por ID não alcança
        # usuários excluídos. A busca por username acima é o fallback previsto.
        resposta = self.get(reverse('lista_auditoria'), {'usuario': removido_pk})
        self.assertEqual(list(resposta.context['page_obj']), [])

    def test_data_inicial_invalida_mostra_erro_preserva_valor_e_ignora_filtro(self):
        log = LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        self.client.force_login(self.admin)
        resposta = self.get(reverse('lista_auditoria'), {'inicio': '31/12/2026'})

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context['filtros']['inicio'], '31/12/2026')
        self.assertContains(resposta, 'Data inicial inválida')
        self.assertContains(resposta, '31/12/2026')
        self.assertContains(resposta, 'alert-danger')
        self.assertEqual([item.pk for item in resposta.context['page_obj']], [log.pk])

    def test_data_final_invalida_mostra_erro_preserva_valor_e_ignora_filtro(self):
        log = LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        self.client.force_login(self.admin)
        resposta = self.get(reverse('lista_auditoria'), {'fim': '2026-99-99'})

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context['filtros']['fim'], '2026-99-99')
        self.assertContains(resposta, 'Data final inválida')
        self.assertContains(resposta, '2026-99-99')
        self.assertContains(resposta, 'alert-danger')
        self.assertEqual([item.pk for item in resposta.context['page_obj']], [log.pk])

    def test_data_invalida_nao_anula_os_demais_filtros(self):
        alvo = LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGIN_SUCESSO, ip=IP,
        )
        LogAuditoria.objects.create(
            usuario=self.admin, acao=LogAuditoria.ACAO_LOGOUT, ip=IP,
        )
        self.client.force_login(self.admin)
        resposta = self.get(reverse('lista_auditoria'), {
            'inicio': 'data-invalida',
            'acao': LogAuditoria.ACAO_LOGIN_SUCESSO,
        })

        self.assertEqual([item.pk for item in resposta.context['page_obj']], [alvo.pk])
        self.assertContains(resposta, 'Data inicial inválida')

    def test_filtros_nao_carregam_todos_os_pacientes_e_usam_only_nos_usuarios(self):
        paciente_sem_log = Paciente.objects.create(
            nome='Paciente Sem Nenhum Log', data_nascimento='2010-01-01', sexo='F',
        )
        self.client.force_login(self.admin)
        resposta = self.get(reverse('lista_auditoria'))

        self.assertNotIn('pacientes', resposta.context)
        self.assertNotContains(resposta, paciente_sem_log.nome)
        self.assertContains(resposta, 'placeholder="Nome ou ID"')

        usuarios = list(resposta.context['usuarios'])
        self.assertTrue(usuarios)
        self.assertIn('telefone', usuarios[0].get_deferred_fields())


class SessaoTests(SimpleTestCase):
    def test_timeout_configurado(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 1800)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
