import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.models import LogAuditoria
from pacientes.models import Paciente
from usuarios.models import Usuario
from .models import AnexoProntuario, Prontuario

CONTEUDO_PDF = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n'


class PermissoesRecepcaoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.recepcao = Usuario.objects.create_user(
            username='recepcao_permissoes', perfil='recepcionista',
        )
        cls.autor = Usuario.objects.create_user(
            username='autor_permissoes', perfil='profissional',
        )
        cls.paciente = Paciente.objects.create(
            nome='Paciente Permissoes',
            data_nascimento='2010-01-01',
            sexo='F',
            nome_responsavel='Responsavel',
            telefone_responsavel='43999999999',
        )
        cls.paciente.profissionais.add(cls.autor)
        cls.registro = Prontuario.objects.create(
            paciente=cls.paciente,
            profissional=cls.autor,
            data_consulta='2026-01-01',
            evolucao='EVOLUCAO_SIGILOSA',
        )

    def setUp(self):
        self._media = tempfile.mkdtemp()
        self._override = override_settings(PRIVATE_MEDIA_ROOT=self._media)
        self._override.enable()
        self.addCleanup(shutil.rmtree, self._media, True)
        self.addCleanup(self._override.disable)
        self.anexo = AnexoProntuario.objects.create(
            prontuario=self.registro,
            arquivo=SimpleUploadedFile(
                'laudo.pdf', CONTEUDO_PDF, content_type='application/pdf',
            ),
            nome_original='laudo.pdf',
            content_type='application/pdf',
            tamanho=len(CONTEUDO_PDF),
            hash_sha256='0' * 64,
            enviado_por=self.autor,
        )

    def test_recepcao_recebe_403_nas_rotas_de_prontuario(self):
        self.client.force_login(self.recepcao)
        rotas = [
            ('criar_prontuario', {'paciente_pk': self.paciente.pk}),
            ('editar_prontuario', {'pk': self.registro.pk}),
            ('detalhe_prontuario', {'pk': self.registro.pk}),
            ('lista_prontuarios', {}),
            ('baixar_anexo', {'pk': self.registro.pk, 'anexo_pk': self.anexo.pk}),
        ]

        for nome, kwargs in rotas:
            metodos = [self.client.get]
            if nome in {'criar_prontuario', 'editar_prontuario'}:
                metodos.append(self.client.post)

            for metodo in metodos:
                with self.subTest(rota=nome, metodo=metodo.__name__):
                    resposta = metodo(reverse(nome, kwargs=kwargs))
                    self.assertEqual(resposta.status_code, 403)

        self.assertEqual(Prontuario.objects.count(), 1)
        self.assertTrue(AnexoProntuario.objects.filter(pk=self.anexo.pk).exists())

    def test_recepcao_ve_detalhe_administrativo_sem_conteudo_clinico(self):
        self.client.force_login(self.recepcao)
        resposta = self.client.get(
            reverse('detalhe_paciente', args=[self.paciente.pk]),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, 'EVOLUCAO_SIGILOSA')

    def test_recepcao_gera_pdf_e_docx_e_registra_auditoria(self):
        self.client.force_login(self.recepcao)

        for formato, assinatura in [('pdf', b'%PDF'), ('docx', b'PK')]:
            with self.subTest(formato=formato):
                resposta = self.client.get(
                    reverse('relatorios_prontuarios'),
                    {'paciente': self.paciente.pk, 'formato': formato},
                )
                self.assertEqual(resposta.status_code, 200)
                self.assertTrue(resposta.content.startswith(assinatura))
                self.assertIn('attachment;', resposta['Content-Disposition'])

                log = (
                    LogAuditoria.objects
                    .filter(
                        acao=LogAuditoria.ACAO_RELATORIO_GERADO,
                        usuario=self.recepcao,
                        paciente=self.paciente,
                    )
                    .order_by('-pk')
                    .first()
                )
                self.assertIsNotNone(log)
                self.assertEqual(log.detalhes.get('formato'), formato)

        self.assertEqual(
            LogAuditoria.objects.filter(
                acao=LogAuditoria.ACAO_RELATORIO_GERADO,
                usuario=self.recepcao,
                paciente=self.paciente,
            ).count(),
            2,
        )
