import os
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase


class CriarAdminTests(TestCase):
    def _rodar(self, **env):
        valores = {
            'ADMIN_USERNAME': '',
            'ADMIN_PASSWORD': '',
            'ADMIN_EMAIL': '',
            'ADMIN_NOME': '',
            'ADMIN_RESET': '',
        }
        valores.update(env)
        with mock.patch.dict(os.environ, valores):
            call_command('criar_admin', stdout=StringIO())

    def test_sem_senha_nao_cria_usuario(self):
        self._rodar()
        self.assertFalse(get_user_model().objects.exists())

    def test_cria_superusuario_com_senha(self):
        self._rodar(
            ADMIN_USERNAME='admin',
            ADMIN_PASSWORD='SenhaForte123',
            ADMIN_EMAIL='admin@example.com',
            ADMIN_NOME='Administrador',
        )
        usuario = get_user_model().objects.get(username='admin')
        self.assertTrue(usuario.is_superuser)
        self.assertTrue(usuario.is_staff)
        self.assertTrue(usuario.ativo)
        self.assertEqual(usuario.perfil, 'admin')
        self.assertEqual(usuario.email, 'admin@example.com')
        self.assertEqual(usuario.first_name, 'Administrador')
        self.assertTrue(usuario.check_password('SenhaForte123'))

    def test_nao_sobrescreve_senha_existente(self):
        self._rodar(ADMIN_USERNAME='admin', ADMIN_PASSWORD='SenhaForte123')
        self._rodar(ADMIN_USERNAME='admin', ADMIN_PASSWORD='OutraSenha456')
        usuario = get_user_model().objects.get(username='admin')
        self.assertTrue(usuario.check_password('SenhaForte123'))

    def test_admin_reset_troca_senha(self):
        self._rodar(ADMIN_USERNAME='admin', ADMIN_PASSWORD='SenhaForte123')
        self._rodar(ADMIN_USERNAME='admin', ADMIN_PASSWORD='OutraSenha456', ADMIN_RESET='1')
        usuario = get_user_model().objects.get(username='admin')
        self.assertTrue(usuario.check_password('OutraSenha456'))
