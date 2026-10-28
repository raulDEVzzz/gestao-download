import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from usuarios.models import Usuario

from .texto import normalizar_texto


class TextoTests(SimpleTestCase):
    def test_normaliza_acentos_e_caixa(self):
        self.assertEqual(normalizar_texto('José'), 'jose')
        self.assertEqual(normalizar_texto('Conceição'), 'conceicao')
        self.assertEqual(normalizar_texto('São'), 'sao')
        self.assertEqual(normalizar_texto(None), '')


class RecursosLocaisTests(SimpleTestCase):
    def test_templates_nao_carregam_recursos_externos(self):
        padrao = re.compile(r'(?:href|src)\s*=\s*["\']https?://|url\(\s*["\']?https?://', re.IGNORECASE)
        for caminho in Path(settings.BASE_DIR, 'templates').rglob('*.html'):
            with self.subTest(template=str(caminho)):
                self.assertIsNone(padrao.search(caminho.read_text(encoding='utf-8')))


class PaginasBasicasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_paginas', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )

    def test_login_renderiza(self):
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)

    def test_dashboard_renderiza(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
