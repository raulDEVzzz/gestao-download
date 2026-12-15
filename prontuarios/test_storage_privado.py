import os
import tempfile
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

import prontuarios.arquivos as arquivos
from prontuarios.arquivos import PrivateFileStorage


class StorageLocalTests(SimpleTestCase):
    def test_grava_le_e_apaga_no_disco_local(self):
        with tempfile.TemporaryDirectory() as raiz, override_settings(PRIVATE_MEDIA_ROOT=raiz):
            storage = PrivateFileStorage()
            nome = storage.save('pacientes/fotos/teste.txt', ContentFile(b'conteudo'))
            self.assertEqual(nome, 'pacientes/fotos/teste.txt')
            self.assertTrue(storage.exists(nome))
            with storage.open(nome, 'rb') as arquivo:
                self.assertEqual(arquivo.read(), b'conteudo')
            self.assertEqual(storage.size(nome), 8)
            storage.delete(nome)
            self.assertFalse(storage.exists(nome))
            self.assertEqual(os.listdir(os.path.join(raiz, 'pacientes', 'fotos')), [])

    def test_deconstruct_mantem_caminho_das_migracoes(self):
        self.assertEqual(
            PrivateFileStorage().deconstruct(),
            ('prontuarios.arquivos.PrivateFileStorage', [], {}),
        )


class StorageS3Tests(SimpleTestCase):
    def test_delega_operacoes_para_o_backend_s3(self):
        falso = mock.Mock()
        falso.save.return_value = 'private/pacientes/fotos/x.txt'
        falso.size.return_value = 7

        with mock.patch.dict(os.environ, {'PRIVATE_STORAGE_BACKEND': 's3'}), \
                mock.patch('prontuarios.arquivos._storage_s3', return_value=falso):
            storage = PrivateFileStorage()
            self.assertEqual(
                storage.save('pacientes/fotos/x.txt', ContentFile(b'conteudo')),
                'private/pacientes/fotos/x.txt',
            )
            falso.save.assert_called_once()
            storage.open('private/pacientes/fotos/x.txt', 'rb')
            falso.open.assert_called_once_with('private/pacientes/fotos/x.txt', 'rb')
            self.assertEqual(storage.size('private/pacientes/fotos/x.txt'), 7)
            storage.delete('private/pacientes/fotos/x.txt')
            falso.delete.assert_called_once_with('private/pacientes/fotos/x.txt')

    def test_endpoint_s3_remove_sinais_e_espacos(self):
        casos = [
            ('https://<abc123>.r2.cloudflarestorage.com', 'https://abc123.r2.cloudflarestorage.com'),
            ('  https://abc123.r2.cloudflarestorage.com  ', 'https://abc123.r2.cloudflarestorage.com'),
            ('', None),
        ]
        for bruto, esperado in casos:
            with self.subTest(bruto=bruto), mock.patch.dict(os.environ, {'S3_ENDPOINT': bruto}):
                self.assertEqual(arquivos._endpoint_s3(), esperado)

    def test_backend_s3_exige_credenciais(self):
        with mock.patch.dict(os.environ, {'PRIVATE_STORAGE_BACKEND': 's3'}), \
                mock.patch.object(arquivos, '_s3_backend', None), \
                mock.patch.dict(os.environ, {
                    'S3_BUCKET_NAME': '',
                    'S3_ACCESS_KEY_ID': '',
                    'S3_SECRET_ACCESS_KEY': '',
                }):
            with self.assertRaises(ImproperlyConfigured):
                arquivos._storage_s3()
