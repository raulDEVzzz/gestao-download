import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.models import LogAuditoria
from pacientes.models import Paciente
from usuarios.models import Usuario

from .auditoria import registrar_versao
from .models import AnexoProntuario, Prontuario, VersaoProntuario

CONTEUDO_PDF = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n'


class RestauracaoVersaoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_restore', perfil='admin')
        cls.autor = Usuario.objects.create_user(username='autor_restore', perfil='profissional')
        cls.colega = Usuario.objects.create_user(username='colega_restore', perfil='profissional')
        cls.paciente = Paciente.objects.create(
            nome='Paciente restauracao', data_nascimento='2010-01-01', sexo='F',
        )
        cls.paciente.profissionais.add(cls.autor, cls.colega)
        cls.registro = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.autor,
            data_consulta='2026-01-01', evolucao='EVOLUCAO_ORIGINAL',
            conduta='CONDUTA_ORIGINAL',
        )

    def setUp(self):
        self._media = tempfile.mkdtemp()
        self._override = override_settings(PRIVATE_MEDIA_ROOT=self._media)
        self._override.enable()
        self.addCleanup(shutil.rmtree, self._media, True)
        self.addCleanup(self._override.disable)
        self.versao_criacao = registrar_versao(
            prontuario=self.registro, usuario=self.autor, acao='criacao',
            motivo='Criação do registro clínico.',
        )

    def url_restaurar(self, versao_pk=None):
        return reverse('restaurar_versao', args=[self.registro.pk, versao_pk or self.versao_criacao.pk])

    def editar(self, evolucao='EVOLUCAO_NOVA', conduta='CONDUTA_NOVA'):
        self.client.force_login(self.autor)
        response = self.client.post(
            reverse('editar_prontuario', args=[self.registro.pk]),
            {
                'tipo_consulta': 'retorno',
                'data_consulta': '2026-01-01',
                'evolucao': evolucao,
                'conduta': conduta,
                'motivo_alteracao': 'Correcao do texto',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.registro.refresh_from_db()
        return VersaoProntuario.objects.filter(
            prontuario=self.registro, acao='edicao',
        ).latest('pk')

    def test_restaurar_volta_campos_e_gera_nova_versao_e_log(self):
        versao_edicao = self.editar()

        response = self.client.post(self.url_restaurar(), {'motivo': 'Voltar ao texto original'})

        self.assertEqual(response.status_code, 302)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_ORIGINAL')
        self.assertEqual(self.registro.conduta, 'CONDUTA_ORIGINAL')

        restauracao = VersaoProntuario.objects.get(
            prontuario=self.registro, acao=VersaoProntuario.ACAO_RESTAURACAO,
        )
        self.assertEqual(restauracao.motivo, 'Voltar ao texto original')
        self.assertEqual(restauracao.alterado_por, self.autor)
        self.assertEqual(restauracao.dados_anteriores['Evolução geral'], 'EVOLUCAO_NOVA')
        self.assertEqual(restauracao.dados_novos['Evolução geral'], 'EVOLUCAO_ORIGINAL')
        self.assertNotEqual(restauracao.pk, versao_edicao.pk)

        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_PRONTUARIO_RESTAURADO)
        self.assertEqual(log.detalhes['restaurado_para_versao_id'], self.versao_criacao.pk)
        self.assertEqual(log.detalhes['versao_id'], restauracao.pk)

    def test_confirmacao_mostra_diferencas(self):
        self.editar()
        self.client.force_login(self.autor)
        response = self.client.get(self.url_restaurar())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Evolução geral')
        self.assertContains(response, 'EVOLUCAO_NOVA')
        self.assertContains(response, 'EVOLUCAO_ORIGINAL')
        self.assertContains(response, 'name="motivo"')

    def test_restaurar_sem_motivo_nao_altera_nem_gera_versao(self):
        self.editar()
        response = self.client.post(self.url_restaurar(), {'motivo': '   '})
        self.assertEqual(response.status_code, 200)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_NOVA')
        self.assertFalse(
            VersaoProntuario.objects.filter(
                prontuario=self.registro, acao=VersaoProntuario.ACAO_RESTAURACAO,
            ).exists()
        )

    def test_colega_nao_autor_nao_restaura_mas_admin_pode(self):
        self.editar()
        self.client.force_login(self.colega)
        response = self.client.post(self.url_restaurar(), {'motivo': 'Teste'})
        self.assertEqual(response.status_code, 403)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_NOVA')

        self.client.force_login(self.admin)
        response = self.client.post(self.url_restaurar(), {'motivo': 'Correcao administrativa'})
        self.assertEqual(response.status_code, 302)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'EVOLUCAO_ORIGINAL')

    def test_restaurar_versao_atual_nao_gera_nova_versao(self):
        versao_edicao = self.editar()
        total = VersaoProntuario.objects.filter(prontuario=self.registro).count()
        response = self.client.post(
            self.url_restaurar(versao_edicao.pk), {'motivo': 'Sem diferenca'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(VersaoProntuario.objects.filter(prontuario=self.registro).count(), total)

    def test_restaurar_versao_de_outro_prontuario_da_404(self):
        outro = Prontuario.objects.create(
            paciente=self.paciente, profissional=self.autor,
            data_consulta='2026-02-01', evolucao='OUTRO REGISTRO',
        )
        versao_alheia = registrar_versao(
            prontuario=outro, usuario=self.autor, acao='criacao',
        )
        self.client.force_login(self.autor)
        response = self.client.post(
            self.url_restaurar(versao_alheia.pk), {'motivo': 'Teste'},
        )
        self.assertEqual(response.status_code, 404)

    def test_restaurar_sincroniza_anexos(self):
        self.client.force_login(self.autor)
        upload = self.client.post(
            reverse('upload_anexo', args=[self.registro.pk]),
            {
                'arquivo': SimpleUploadedFile(
                    'documento.pdf', CONTEUDO_PDF, content_type='application/pdf',
                ),
                'motivo': 'Laudo',
            },
        )
        self.assertEqual(upload.status_code, 302)
        anexo = AnexoProntuario.objects.get(prontuario=self.registro)
        versao_anexo = VersaoProntuario.objects.get(
            prontuario=self.registro, acao=VersaoProntuario.ACAO_ANEXO_ADICIONADO,
        )

        # Volta para a criação (sem anexo): o anexo sai da lista ativa.
        response = self.client.post(self.url_restaurar(), {'motivo': 'Voltar sem anexo'})
        self.assertEqual(response.status_code, 302)
        anexo.refresh_from_db()
        self.assertFalse(anexo.ativo)

        # Volta para a versão do anexo: ele reaparece ativo.
        response = self.client.post(
            self.url_restaurar(versao_anexo.pk), {'motivo': 'Trazer o anexo de volta'},
        )
        self.assertEqual(response.status_code, 302)
        anexo.refresh_from_db()
        self.assertTrue(anexo.ativo)
        self.assertIsNone(anexo.removido_em)
        self.assertIsNone(anexo.removido_por_id)
