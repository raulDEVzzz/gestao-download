import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from django.contrib.admin.sites import AdminSite
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from pacientes.admin import PacienteAdmin, PacienteAdminForm
from pacientes.arquivos import FOTO_QUALIDADE, _opcoes_gravacao
from pacientes.forms import PacienteForm
from pacientes.models import Paciente
from prontuarios.arquivos import PrivateFileStorage
from usuarios.models import Usuario


def imagem_bytes(formato='PNG', tamanho=(16, 16), modo='RGB', cor='white'):
    buffer = BytesIO()
    Image.new(modo, tamanho, cor).save(buffer, format=formato)
    return buffer.getvalue()


def imagem_com_exif_bytes(orientacao=6, tamanho=(40, 20)):
    buffer = BytesIO()
    imagem = Image.new('RGB', tamanho, 'white')
    exif = Image.Exif()
    exif[0x0112] = orientacao
    exif[0x8825] = {
        1: 'S',
        2: (IFDRational(12, 1), IFDRational(34, 1), IFDRational(56, 1)),
    }
    imagem.save(buffer, format='JPEG', exif=exif)
    return buffer.getvalue()


def imagem_animada_webp_bytes(quadros=2, tamanho=(16, 16)):
    imagens = [
        Image.new('RGB', tamanho, cor)
        for cor in ('red', 'blue', 'green')[:quadros]
    ]
    buffer = BytesIO()
    imagens[0].save(
        buffer, format='WEBP', save_all=True, append_images=imagens[1:],
        duration=100, loop=0,
    )
    return buffer.getvalue()


def abrir_foto(paciente):
    return Image.open(Path(paciente.foto.path))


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
        self.paciente.refresh_from_db()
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

    def test_upload_remove_exif_e_gps_e_aplica_orientacao(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'retrato.jpg', imagem_com_exif_bytes(), content_type='image/jpeg',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.format, 'JPEG')
            self.assertEqual(imagem.size, (20, 40))
            self.assertFalse(dict(imagem.getexif()))
            self.assertFalse(imagem.getexif().get_ifd(0x8825))

    def test_upload_redimensiona_imagem_larga(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'larga.png', imagem_bytes('PNG', (5000, 1000)), content_type='image/png',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.width, 4096)
            self.assertIn(imagem.height, (819, 820))

    def test_upload_redimensiona_imagem_alta(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'alta.png', imagem_bytes('PNG', (1000, 5000)), content_type='image/png',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.height, 4096)
            self.assertIn(imagem.width, (819, 820))

    def test_upload_png_com_transparencia_preserva_alfa(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'transparente.png', imagem_bytes('PNG', (16, 16), 'RGBA', (255, 0, 0, 0)),
                content_type='image/png',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.format, 'PNG')
            self.assertEqual(imagem.mode, 'RGBA')
            self.assertEqual(imagem.getpixel((0, 0))[3], 0)

    def test_admin_django_sanitiza_foto_antes_de_gravar(self):
        form = PacienteAdminForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'retrato.jpg', imagem_com_exif_bytes(), content_type='image/jpeg',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.format, 'JPEG')
            self.assertEqual(imagem.size, (20, 40))
            self.assertFalse(dict(imagem.getexif()))
            self.assertFalse(imagem.getexif().get_ifd(0x8825))

    def test_admin_django_limpa_foto_e_remove_arquivo(self):
        nome = self.anexar_foto()
        caminho = Path(self._media) / nome
        form = PacienteAdminForm(
            data=dados_paciente(**{'foto-clear': 'on'}),
            instance=self.paciente,
        )
        self.assertTrue(form.is_valid(), form.errors)
        admin = PacienteAdmin(Paciente, AdminSite())
        request = RequestFactory().post('/admin/')
        request.user = self.admin

        with self.captureOnCommitCallbacks(execute=True):
            admin.save_model(request, form.instance, form, change=True)

        self.paciente.refresh_from_db()
        self.assertFalse(self.paciente.foto)
        self.assertFalse(caminho.exists())

    def test_upload_rejeita_arquivo_vazio(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile('vazio.png', b'', content_type='image/png')},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('foto', form.errors)

    @override_settings(FOTO_MAX_PIXELS=100)
    def test_upload_rejeita_imagem_acima_do_limite_de_pixels(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'grande.png', imagem_bytes('PNG', (16, 16)), content_type='image/png',
            )},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('foto', form.errors)
        self.assertIn('pixels', str(form.errors['foto']))

    def test_upload_webp_rgba_preserva_formato_e_alfa(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'transparente.webp',
                imagem_bytes('WEBP', (16, 16), 'RGBA', (255, 0, 0, 0)),
                content_type='image/webp',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.format, 'WEBP')
            self.assertEqual(imagem.mode, 'RGBA')
            self.assertEqual(imagem.getpixel((0, 0))[3], 0)

    def test_upload_webp_animado_achata_para_primeiro_quadro(self):
        form = PacienteForm(
            data=dados_paciente(),
            files={'foto': SimpleUploadedFile(
                'animado.webp', imagem_animada_webp_bytes(),
                content_type='image/webp',
            )},
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        with abrir_foto(paciente) as imagem:
            self.assertEqual(imagem.format, 'WEBP')
            self.assertFalse(getattr(imagem, 'is_animated', False))
            self.assertEqual(getattr(imagem, 'n_frames', 1), 1)

    def test_edicao_sem_nova_foto_mantem_a_existente(self):
        nome = self.anexar_foto()
        form = PacienteForm(
            data=dados_paciente(nome='Paciente Editado'), instance=self.paciente,
        )
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()

        self.assertEqual(paciente.foto.name, nome)
        self.assertTrue((Path(self._media) / nome).is_file())

    def test_limpar_foto_pelo_formulario(self):
        nome = self.anexar_foto()
        caminho = Path(self._media) / nome
        form = PacienteForm(
            data=dados_paciente(remover_foto='on'),
            instance=self.paciente,
        )
        self.assertTrue(form.is_valid(), form.errors)
        with self.captureOnCommitCallbacks(execute=True):
            paciente = form.save()

        self.assertFalse(paciente.foto)
        self.assertFalse(caminho.exists())

        paciente.refresh_from_db()
        self.assertFalse(paciente.foto)

    def test_opcoes_de_gravacao_jpeg_mantem_qualidade_90(self):
        self.assertEqual(FOTO_QUALIDADE, 90)
        self.assertEqual(
            _opcoes_gravacao('JPEG'), {'quality': 90, 'optimize': True},
        )
