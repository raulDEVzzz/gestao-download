import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from pacientes.forms import PacienteForm
from pacientes.models import Paciente
from prontuarios.arquivos import PrivateFileStorage
from usuarios.models import Usuario


def imagem_bytes(formato='PNG'):
    buffer = BytesIO()
    Image.new('RGB', (16, 16), 'white').save(buffer, format=formato)
    return buffer.getvalue()


def dados_paciente(**extras):
    dados = dict(
        nome='Paciente Foto', data_nascimento='2010-01-01', sexo='F',
        telefone='43999999999', nome_responsavel='Responsavel',
        parentesco_responsavel='Mae', telefone_responsavel='43999999999',
    )
    dados.update(extras)
    return dados


class FotoPrivadaTests(TestCase):
    def setUp(self):
        self._media = tempfile.mkdtemp()
        self._override = override_settings(PRIVATE_MEDIA_ROOT=self._media)
        self._override.enable()
        self.addCleanup(shutil.rmtree, self._media, True)
        self.addCleanup(self._override.disable)

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_foto', perfil='admin')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_foto', perfil='recepcionista')
        cls.vinculado = Usuario.objects.create_user(username='vinculado_foto', perfil='profissional')
        cls.fora = Usuario.objects.create_user(username='fora_foto', perfil='profissional')
        cls.paciente = Paciente.objects.create(
            nome='Paciente com foto', data_nascimento='2010-01-01', sexo='F',
            telefone='43999999999', nome_responsavel='Responsavel',
            parentesco_responsavel='Mae', telefone_responsavel='43999999999',
        )
        cls.paciente.profissionais.add(cls.vinculado)

    def anexar_foto(self):
        self.paciente.foto.save('retrato.png', ContentFile(imagem_bytes()), save=True)
        return self.paciente.foto.name

    def test_storage_e_privado_com_nome_uuid(self):
        self.assertIsInstance(Paciente._meta.get_field('foto').storage, PrivateFileStorage)
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile('retrato.png', imagem_bytes(), content_type='image/png')},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()
        self.assertRegex(paciente.foto.name, r'^pacientes/fotos/[0-9a-f]{32}\.png$')
        self.assertTrue((Path(self._media) / paciente.foto.name).is_file())

    def test_foto_nao_e_servida_por_media_nem_por_private_media(self):
        nome = self.anexar_foto()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(f'/media/{nome}').status_code, 404)
        self.assertEqual(self.client.get(f'/private_media/{nome}').status_code, 404)

    def test_view_exige_login(self):
        nome = self.anexar_foto()
        self.assertEqual(self.client.get(reverse('foto_paciente', args=[self.paciente.pk])).status_code, 302)
        self.assertTrue(nome)

    def test_view_nega_profissional_sem_vinculo(self):
        self.anexar_foto()
        self.client.force_login(self.fora)
        self.assertEqual(self.client.get(reverse('foto_paciente', args=[self.paciente.pk])).status_code, 404)

    def test_view_libera_vinculado_admin_e_recepcao_com_cabecalhos(self):
        self.anexar_foto()
        for usuario in [self.vinculado, self.admin, self.recepcao]:
            self.client.force_login(usuario)
            resposta = self.client.get(reverse('foto_paciente', args=[self.paciente.pk]))
            self.assertEqual(resposta.status_code, 200)
            self.assertEqual(resposta['Cache-Control'], 'private, no-store')
            self.assertEqual(resposta['X-Content-Type-Options'], 'nosniff')
            self.assertEqual(resposta['Content-Type'], 'image/png')

    def test_view_sem_foto_devolve_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('foto_paciente', args=[self.paciente.pk])).status_code, 404)

    def test_upload_rejeita_arquivo_que_nao_e_imagem(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile('retrato.png', b'not an image', content_type='image/png')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('foto', form.errors)

    def test_upload_rejeita_arquivo_maior_que_5_mb(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile('retrato.png', b'x' * (5 * 1024 * 1024 + 1), content_type='image/png')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('foto', form.errors)

    def test_upload_rejeita_extensao_proibida(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile('retrato.gif', imagem_bytes('GIF'), content_type='image/gif')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('foto', form.errors)

    def test_admin_django_usa_mesma_validacao_de_foto(self):
        from pacientes.admin import PacienteAdminForm
        form = PacienteAdminForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile('retrato.png', b'not an image', content_type='image/png')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('foto', form.errors)

    def test_upload_aceita_extensoes_permitidas(self):
        for nome, formato in [('retrato.jpg', 'JPEG'), ('retrato.jpeg', 'JPEG'), ('retrato.webp', 'WEBP')]:
            form = PacienteForm(
                data=dados_paciente(),
                files={'foto': SimpleUploadedFile(nome, imagem_bytes(formato), content_type='image/jpeg')},
            )
            self.assertTrue(form.is_valid(), form.errors)
