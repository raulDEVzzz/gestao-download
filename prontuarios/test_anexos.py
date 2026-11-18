import os
import shutil
import tempfile
import zipfile
from io import BytesIO
from unittest.mock import patch

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.fields.files import FieldFile
from django.test import TestCase, override_settings
from django.urls import reverse

from auditoria.services import FalhaAuditoriaObrigatoria
from pacientes.models import Paciente
from usuarios.models import Usuario
from .models import AnexoProntuario, Prontuario, VersaoProntuario

CONTEUDO_PDF = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n'


def pdf_valido(nome='documento.pdf'):
    return SimpleUploadedFile(nome, CONTEUDO_PDF, content_type='application/pdf')


def imagem_valida(nome='foto.png', formato='PNG', content_type='image/png'):
    buffer = BytesIO()
    Image.new('RGB', (12, 12), 'white').save(buffer, format=formato)
    return SimpleUploadedFile(nome, buffer.getvalue(), content_type=content_type)


def documento_valido(nome, membros):
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, 'w') as pacote:
        for membro in membros:
            pacote.writestr(membro, 'conteudo')
    return SimpleUploadedFile(nome, buffer.getvalue(), content_type='application/octet-stream')


class AnexosTests(TestCase):
    def setUp(self):
        self._media = tempfile.mkdtemp()
        self._override = override_settings(PRIVATE_MEDIA_ROOT=self._media)
        self._override.enable()
        self.addCleanup(shutil.rmtree, self._media, True)
        self.addCleanup(self._override.disable)

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_anexo', perfil='admin')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_anexo', perfil='recepcionista')
        cls.autor = Usuario.objects.create_user(username='autor_anexo', perfil='profissional')
        cls.colega = Usuario.objects.create_user(username='colega_anexo', perfil='profissional')
        cls.fora = Usuario.objects.create_user(username='fora_anexo', perfil='profissional')
        cls.paciente = Paciente.objects.create(nome='Paciente anexo', data_nascimento='2010-01-01', sexo='F')
        cls.paciente.profissionais.add(cls.autor, cls.colega)
        cls.registro = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.autor,
            data_consulta='2026-01-01', evolucao='Evolucao inicial',
        )

    def url_upload(self):
        return reverse('upload_anexo', args=[self.registro.pk])

    def arquivos_gravados(self):
        storage = AnexoProntuario._meta.get_field('arquivo').storage
        return [
            os.path.join(raiz, nome)
            for raiz, _, nomes in os.walk(storage.location)
            for nome in nomes
        ]

    def enviar(self, arquivo, motivo=''):
        return self.client.post(self.url_upload(), {'arquivo': arquivo, 'motivo': motivo})

    def test_upload_valido_grava_arquivo_registro_e_versao(self):
        self.client.force_login(self.autor)
        response = self.enviar(pdf_valido(), 'Laudo inicial')
        self.assertRedirects(response, reverse('detalhe_prontuario', args=[self.registro.pk]))
        anexo = AnexoProntuario.objects.get()
        self.assertTrue(anexo.ativo)
        self.assertEqual(anexo.nome_original, 'documento.pdf')
        self.assertEqual(anexo.tamanho, len(CONTEUDO_PDF))
        self.assertEqual(anexo.content_type, 'application/pdf')
        self.assertEqual(len(anexo.hash_sha256), 64)
        self.assertEqual(anexo.enviado_por, self.autor)
        self.assertTrue(anexo.arquivo.name.startswith(f'prontuarios/{self.paciente.pk}/'))
        self.assertNotIn('documento', anexo.arquivo.name)
        self.assertTrue(anexo.arquivo.storage.exists(anexo.arquivo.name))
        versao = VersaoProntuario.objects.get(prontuario=self.registro)
        self.assertEqual(versao.acao, 'anexo_adicionado')
        self.assertEqual(versao.motivo, 'Laudo inicial')
        self.assertEqual(versao.dados_anteriores['Anexos'], [])
        self.assertEqual(len(versao.dados_novos['Anexos']), 1)

    def test_upload_imagem_valida(self):
        self.client.force_login(self.autor)
        self.assertRedirects(self.enviar(imagem_valida()), reverse('detalhe_prontuario', args=[self.registro.pk]))
        anexo = AnexoProntuario.objects.get()
        self.assertEqual(anexo.content_type, 'image/png')
        self.assertTrue(anexo.arquivo.name.endswith('.png'))

    def test_docx_e_odt_validos(self):
        self.client.force_login(self.autor)
        self.assertRedirects(
            self.enviar(documento_valido('laudo.docx', ['[Content_Types].xml', 'word/document.xml'])),
            reverse('detalhe_prontuario', args=[self.registro.pk]),
        )
        self.assertRedirects(
            self.enviar(documento_valido('laudo.odt', ['mimetype', 'content.xml'])),
            reverse('detalhe_prontuario', args=[self.registro.pk]),
        )
        self.assertEqual(AnexoProntuario.objects.count(), 2)

    def test_zip_sem_estrutura_de_documento_rejeitado(self):
        self.client.force_login(self.autor)
        self.enviar(documento_valido('falso.docx', ['outro.txt']))
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_arquivo_grande_rejeitado_sem_gravar(self):
        self.client.force_login(self.autor)
        grande = SimpleUploadedFile('grande.pdf', b'%PDF-1.4\n' + b'0' * (10 * 1024 * 1024), content_type='application/pdf')
        self.enviar(grande)
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(VersaoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_extensao_proibida_rejeitada_sem_gravar(self):
        self.client.force_login(self.autor)
        self.enviar(SimpleUploadedFile('malicioso.exe', b'MZ executavel', content_type='application/octet-stream'))
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(VersaoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_pdf_falso_rejeitado_sem_gravar(self):
        self.client.force_login(self.autor)
        self.enviar(SimpleUploadedFile('falso.pdf', b'isto nao e um pdf', content_type='application/pdf'))
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(VersaoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_imagem_corrompida_rejeitada_sem_gravar(self):
        self.client.force_login(self.autor)
        self.enviar(SimpleUploadedFile('corrompida.png', b'nao e imagem', content_type='image/png'))
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(VersaoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_imagem_com_conteudo_divergente_da_extensao_rejeitada(self):
        self.client.force_login(self.autor)
        self.enviar(imagem_valida('falsa.jpg', formato='PNG', content_type='image/jpeg'))
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_imagem_acima_do_limite_de_pixels_rejeitada(self):
        self.client.force_login(self.autor)
        with override_settings(ANEXO_MAX_PIXELS=100):
            self.enviar(imagem_valida())
        self.assertEqual(AnexoProntuario.objects.count(), 0)
        self.assertEqual(self.arquivos_gravados(), [])

    def test_profissional_sem_vinculo_recebe_404(self):
        self.client.force_login(self.fora)
        self.assertEqual(self.enviar(pdf_valido()).status_code, 404)
        self.assertEqual(AnexoProntuario.objects.count(), 0)

    def test_recepcao_recebe_403(self):
        self.client.force_login(self.recepcao)
        self.assertEqual(self.enviar(pdf_valido()).status_code, 403)
        self.assertEqual(self.client.post(reverse('remover_anexo', args=[self.registro.pk, 1])).status_code, 403)
        # O download pela recepção é permitido e está coberto em
        # test_permissoes_recepcao.PermissoesRecepcaoTests.
        self.assertEqual(AnexoProntuario.objects.count(), 0)

    def test_admin_pode_enviar_baixar_e_remover(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.enviar(pdf_valido()), reverse('detalhe_prontuario', args=[self.registro.pk]))
        anexo = AnexoProntuario.objects.get()
        self.assertEqual(self.client.get(reverse('baixar_anexo', args=[self.registro.pk, anexo.pk])).status_code, 200)
        self.assertRedirects(
            self.client.post(reverse('remover_anexo', args=[self.registro.pk, anexo.pk])),
            reverse('detalhe_prontuario', args=[self.registro.pk]),
        )
        anexo.refresh_from_db()
        self.assertFalse(anexo.ativo)

    def test_download_tem_cabecalhos_corretos(self):
        self.client.force_login(self.autor)
        self.enviar(pdf_valido())
        anexo = AnexoProntuario.objects.get()
        response = self.client.get(reverse('baixar_anexo', args=[self.registro.pk, anexo.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="documento.pdf"')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(b''.join(response.streaming_content), CONTEUDO_PDF)

    def test_private_media_nao_responde_por_url_direta(self):
        self.client.force_login(self.autor)
        self.enviar(pdf_valido())
        anexo = AnexoProntuario.objects.get()
        self.assertEqual(self.client.get(f'/private_media/{anexo.arquivo.name}').status_code, 404)
        self.assertEqual(self.client.get(f'/media/{anexo.arquivo.name}').status_code, 404)
        with self.assertRaises(ValueError):
            anexo.arquivo.storage.url(anexo.arquivo.name)

    def test_remocao_logica_preserva_arquivo_e_gera_versao(self):
        self.client.force_login(self.autor)
        self.enviar(pdf_valido())
        anexo = AnexoProntuario.objects.get()
        caminho = anexo.arquivo.path
        response = self.client.post(
            reverse('remover_anexo', args=[self.registro.pk, anexo.pk]),
            {'motivo': 'Arquivo duplicado'},
        )
        self.assertRedirects(response, reverse('detalhe_prontuario', args=[self.registro.pk]))
        anexo.refresh_from_db()
        self.assertFalse(anexo.ativo)
        self.assertIsNotNone(anexo.removido_em)
        self.assertEqual(anexo.removido_por, self.autor)
        self.assertTrue(os.path.exists(caminho))
        versao = VersaoProntuario.objects.filter(acao='anexo_removido').get()
        self.assertEqual(versao.motivo, 'Arquivo duplicado')
        self.assertEqual(len(versao.dados_anteriores['Anexos']), 1)
        self.assertEqual(versao.dados_novos['Anexos'], [])
        self.assertEqual(self.client.get(reverse('baixar_anexo', args=[self.registro.pk, anexo.pk])).status_code, 404)

    def test_remocao_por_outro_profissional_e_negada(self):
        self.client.force_login(self.autor)
        self.enviar(pdf_valido())
        anexo = AnexoProntuario.objects.get()
        self.client.force_login(self.colega)
        self.assertEqual(
            self.client.post(reverse('remover_anexo', args=[self.registro.pk, anexo.pk])).status_code,
            403,
        )
        anexo.refresh_from_db()
        self.assertTrue(anexo.ativo)

    def test_detalhe_lista_anexos_ativos_e_formulario(self):
        self.client.force_login(self.autor)
        self.enviar(pdf_valido())
        response = self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk]))
        self.assertContains(response, 'documento.pdf')
        self.assertContains(response, reverse('upload_anexo', args=[self.registro.pk]))
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.assertContains(response, 'aria-label="Baixar anexo documento.pdf"')
        self.assertContains(response, 'aria-label="Remover anexo documento.pdf"')
        self.assertContains(response, 'aria-label="Motivo da remoção"')
        self.assertContains(response, 'for="id_arquivo"')
        self.assertContains(response, 'for="id_motivo"')

    def test_falha_no_log_de_auditoria_nao_deixa_anexo_nem_arquivo(self):
        self.client.force_login(self.autor)
        with (
            patch(
                'prontuarios.views.registrar_log',
                side_effect=FalhaAuditoriaObrigatoria('falha'),
            ),
            self.assertRaises(FalhaAuditoriaObrigatoria),
        ):
            self.enviar(pdf_valido())
        self.assertFalse(AnexoProntuario.objects.exists())
        self.assertFalse(VersaoProntuario.objects.exists())
        self.assertEqual(self.arquivos_gravados(), [])

    def test_falha_na_versao_nao_deixa_anexo_nem_arquivo(self):
        self.client.force_login(self.autor)
        with (
            patch('prontuarios.views.registrar_versao', side_effect=RuntimeError('falha')),
            self.assertRaisesRegex(RuntimeError, 'falha'),
        ):
            self.enviar(pdf_valido())
        self.assertFalse(AnexoProntuario.objects.exists())
        self.assertFalse(VersaoProntuario.objects.exists())
        self.assertEqual(self.arquivos_gravados(), [])

    def test_falha_na_limpeza_nao_mascara_excecao_original(self):
        self.client.force_login(self.autor)
        with (
            patch('prontuarios.views.registrar_log', side_effect=RuntimeError('original')),
            patch.object(FieldFile, 'delete', side_effect=OSError('disco')),
            self.assertLogs('prontuarios.views', level='WARNING') as logs,
            self.assertRaisesRegex(RuntimeError, 'original'),
        ):
            self.enviar(pdf_valido())
        self.assertIn('Falha ao remover arquivo órfão', '\n'.join(logs.output))

    def criar_anexos(self, quantidade):
        for indice in range(quantidade):
            AnexoProntuario.objects.create(
                prontuario=self.registro,
                arquivo=SimpleUploadedFile(
                    f'laudo-{indice}.pdf', CONTEUDO_PDF,
                    content_type='application/pdf',
                ),
                nome_original=f'laudo-{indice}.pdf',
                content_type='application/pdf',
                tamanho=len(CONTEUDO_PDF),
                hash_sha256='0' * 64,
                enviado_por=self.autor,
            )

    def test_anexos_paginados_em_dez(self):
        self.criar_anexos(15)
        self.client.force_login(self.autor)
        url = reverse('detalhe_prontuario', args=[self.registro.pk])

        resposta = self.client.get(url)
        self.assertEqual(len(resposta.context['page_anexos']), 10)
        self.assertEqual(resposta.context['total_anexos'], 15)
        self.assertContains(resposta, '15 anexos')
        self.assertContains(resposta, 'laudo-14.pdf')
        self.assertNotContains(resposta, 'laudo-0.pdf')

        resposta = self.client.get(url, {'pagina_anexos': 2})
        self.assertEqual(len(resposta.context['page_anexos']), 5)
        self.assertContains(resposta, 'laudo-0.pdf')
        self.assertNotContains(resposta, 'laudo-14.pdf')

    def test_paginacao_cruzada_preserva_a_outra_lista(self):
        self.criar_anexos(15)
        for _ in range(15):
            VersaoProntuario.objects.create(
                prontuario=self.registro, acao='edicao', alterado_por=self.autor,
            )
        self.client.force_login(self.autor)
        url = reverse('detalhe_prontuario', args=[self.registro.pk])

        resposta = self.client.get(url, {'pagina_versoes': 2})
        self.assertContains(resposta, 'pagina_versoes=2&amp;pagina_anexos=2')

        resposta = self.client.get(url, {'pagina_anexos': 2})
        self.assertContains(resposta, 'pagina_anexos=2&amp;pagina_versoes=2')
