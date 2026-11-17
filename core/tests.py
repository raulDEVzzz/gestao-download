import importlib
import os
import re
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from usuarios.models import Usuario

from . import acesso
from . import settings as project_settings
from .apps import registrar_diagnostico_inicial
from .texto import normalizar_telefone, normalizar_texto


class TextoTests(SimpleTestCase):
    def test_normaliza_acentos_e_caixa(self):
        self.assertEqual(normalizar_texto('José'), 'jose')
        self.assertEqual(normalizar_texto('Conceição'), 'conceicao')
        self.assertEqual(normalizar_texto('São'), 'sao')
        self.assertEqual(normalizar_texto(None), '')

    def test_normaliza_telefone_com_10_e_11_digitos(self):
        self.assertEqual(normalizar_telefone('43 3333-4444'), '(43) 3333-4444')
        self.assertEqual(normalizar_telefone('(43) 99999-9999'), '(43) 99999-9999')
        self.assertEqual(normalizar_telefone('43999999999'), '(43) 99999-9999')

    def test_telefone_invalido_vira_vazio(self):
        for valor in [None, '', '   ', '123456789', '123456789012', 'abcdefghij', '43 9999-999']:
            with self.subTest(valor=valor):
                self.assertEqual(normalizar_telefone(valor), '')


class RecursosLocaisTests(SimpleTestCase):
    def test_templates_nao_carregam_recursos_externos(self):
        padrao = re.compile(r'(?:href|src)\s*=\s*["\']https?://|url\(\s*["\']?https?://', re.IGNORECASE)
        for caminho in Path(settings.BASE_DIR, 'templates').rglob('*.html'):
            with self.subTest(template=str(caminho)):
                self.assertIsNone(padrao.search(caminho.read_text(encoding='utf-8')))


class MensagensTests(TestCase):
    def test_messages_error_renderiza_alert_danger(self):
        resposta = self.client.post(reverse('login'), {
            'username': 'usuario_inexistente_g02',
            'password': 'senha-incorreta',
        })
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'alert-danger')
        self.assertNotContains(resposta, 'alert-error')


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


class AcessibilidadeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_acessibilidade', password='SenhaAdmin2026!',
            perfil='admin', telefone='43999999999',
        )

    def test_toggle_da_sidebar_tem_rotulo_e_estado(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('dashboard'))
        self.assertContains(resposta, 'id="sidebarToggle"')
        self.assertContains(resposta, 'aria-label="Abrir menu"')
        self.assertContains(resposta, 'aria-expanded="true"')
        self.assertContains(resposta, 'aria-controls="sidebar-wrapper"')

    def test_alertas_tem_botao_fechar_rotulado(self):
        resposta = self.client.post(reverse('login'), {
            'username': 'usuario_inexistente_g03',
            'password': 'senha-incorreta',
        })
        self.assertContains(resposta, 'aria-label="Fechar"')

    def test_lista_de_usuarios_rotula_acoes(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('lista_usuarios'))
        self.assertContains(resposta, 'aria-label="Editar ')
        self.assertContains(resposta, 'aria-label="Redefinir senha de ')

    def test_busca_de_pacientes_tem_rotulo(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('lista_pacientes'))
        self.assertContains(resposta, 'for="busca-pacientes"')
        self.assertContains(resposta, 'id="busca-pacientes"')
        self.assertContains(resposta, 'aria-label="Buscar"')


@contextmanager
def configuracao_recarregada(**variaveis):
    """Recarrega core.settings com ambiente isolado e restaura o estado original."""
    estado_original = dict(project_settings.__dict__)
    try:
        with patch.dict(os.environ, variaveis, clear=True), patch('dotenv.load_dotenv'):
            importlib.reload(project_settings)
            yield project_settings
    finally:
        project_settings.__dict__.clear()
        project_settings.__dict__.update(estado_original)


def ambiente_producao(**extras):
    ambiente = {
        'DEBUG': 'False',
        'SECRET_KEY': 'chave-de-teste-segura-com-mais-de-50-caracteres-para-producao',
        'ALLOWED_HOSTS': 'example.com',
    }
    ambiente.update(extras)
    return ambiente


class DatabaseUrlTests(SimpleTestCase):
    def test_decodifica_usuario_senha_e_nome_do_banco(self):
        senha = 'p@ss:word%'
        url = (
            f'postgresql://us%40rio:{quote(senha, safe="")}'
            '@db.example:5433/banco%20teste'
        )

        config = project_settings.parse_database_url(url)

        self.assertEqual(config['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(config['USER'], 'us@rio')
        self.assertEqual(config['PASSWORD'], senha)
        self.assertEqual(config['NAME'], 'banco teste')
        self.assertEqual(config['HOST'], 'db.example')
        self.assertEqual(config['PORT'], 5433)

    def test_porta_padrao_do_postgresql(self):
        config = project_settings.parse_database_url(
            'postgresql://usuario:senha@host/banco',
        )
        self.assertEqual(config['PORT'], 5432)

    def test_url_sem_credenciais_preserva_none(self):
        config = project_settings.parse_database_url('postgresql://host/banco')
        self.assertIsNone(config['USER'])
        self.assertIsNone(config['PASSWORD'])


class BancoDeDadosProducaoTests(SimpleTestCase):
    def test_debug_true_usa_sqlite_sem_database_url(self):
        with configuracao_recarregada(DEBUG='True'):
            self.assertEqual(
                project_settings.DATABASES['default']['ENGINE'],
                'django.db.backends.sqlite3',
            )

    def test_debug_false_sem_database_url_falha(self):
        with (
            self.assertRaisesMessage(ImproperlyConfigured, 'DATABASE_URL'),
            configuracao_recarregada(**ambiente_producao()),
        ):
            pass

    def test_debug_false_com_allow_sqlite_usa_sqlite(self):
        with configuracao_recarregada(**ambiente_producao(ALLOW_SQLITE='True')):
            self.assertTrue(project_settings.ALLOW_SQLITE)
            self.assertEqual(
                project_settings.DATABASES['default']['ENGINE'],
                'django.db.backends.sqlite3',
            )

    def test_debug_false_com_database_url_usa_postgresql(self):
        with configuracao_recarregada(
            **ambiente_producao(
                DATABASE_URL='postgresql://usuario:senha@host/banco',
            )
        ):
            self.assertEqual(
                project_settings.DATABASES['default']['ENGINE'],
                'django.db.backends.postgresql',
            )
            self.assertEqual(project_settings.DATABASES['default']['NAME'], 'banco')

    def test_recarga_restaura_ambiente_e_configuracao(self):
        ambiente_original = dict(os.environ)
        debug_original = project_settings.DEBUG
        databases_original = project_settings.DATABASES

        with configuracao_recarregada(DEBUG='True'):
            self.assertTrue(project_settings.DEBUG)

        self.assertEqual(dict(os.environ), ambiente_original)
        self.assertEqual(project_settings.DEBUG, debug_original)
        self.assertIs(project_settings.DATABASES, databases_original)


class HstsTests(SimpleTestCase):
    def test_redirect_desligado_define_hsts_zero(self):
        with configuracao_recarregada(
            **ambiente_producao(
                ALLOW_SQLITE='True',
                SECURE_SSL_REDIRECT='False',
            )
        ):
            self.assertFalse(project_settings.SECURE_SSL_REDIRECT)
            self.assertEqual(project_settings.SECURE_HSTS_SECONDS, 0)

    def test_redirect_ligado_mantem_hsts_de_um_ano(self):
        with configuracao_recarregada(
            **ambiente_producao(
                ALLOW_SQLITE='True',
                SECURE_SSL_REDIRECT='True',
            )
        ):
            self.assertTrue(project_settings.SECURE_SSL_REDIRECT)
            self.assertEqual(project_settings.SECURE_HSTS_SECONDS, 31536000)

    def test_debug_mantem_hsts_zero(self):
        with configuracao_recarregada(DEBUG='True', SECURE_SSL_REDIRECT='True'):
            self.assertEqual(project_settings.SECURE_HSTS_SECONDS, 0)

    def test_valor_explicito_de_hsts_prevalece(self):
        with configuracao_recarregada(
            **ambiente_producao(
                ALLOW_SQLITE='True',
                SECURE_SSL_REDIRECT='False',
                SECURE_HSTS_SECONDS='600',
            )
        ):
            self.assertEqual(project_settings.SECURE_HSTS_SECONDS, 600)


class ValidacaoAcessoTests(SimpleTestCase):
    @override_settings(
        ACESSO_HORARIO_INICIO='08:00',
        ACESSO_HORARIO_FIM='18:00',
        ACESSO_REDES_PERMITIDAS=['10.0.0.0/8', '192.168.0.0/16', '::1/128'],
    )
    def test_configuracao_valida_retorna_faixa_e_redes(self):
        inicio, fim, redes = acesso.validar_configuracao_acesso()
        self.assertEqual(inicio.strftime('%H:%M'), '08:00')
        self.assertEqual(fim.strftime('%H:%M'), '18:00')
        self.assertEqual(len(redes), 3)

    @override_settings(ACESSO_HORARIO_INICIO=None, ACESSO_HORARIO_FIM=None)
    def test_usa_padrao_08_as_18_quando_nao_configurado(self):
        inicio, fim, _ = acesso.validar_configuracao_acesso()
        self.assertEqual(inicio.strftime('%H:%M'), '08:00')
        self.assertEqual(fim.strftime('%H:%M'), '18:00')

    @override_settings(ACESSO_HORARIO_INICIO='25:00')
    def test_horario_fora_do_formato_levanta_improperly_configured(self):
        with self.assertRaises(ImproperlyConfigured):
            acesso.validar_configuracao_acesso()

    @override_settings(ACESSO_HORARIO_INICIO='8h')
    def test_horario_sem_dois_pontos_levanta_improperly_configured(self):
        with self.assertRaises(ImproperlyConfigured):
            acesso.validar_configuracao_acesso()

    @override_settings(ACESSO_HORARIO_INICIO='18:00', ACESSO_HORARIO_FIM='08:00')
    def test_inicio_maior_que_fim_levanta_improperly_configured(self):
        with self.assertRaises(ImproperlyConfigured):
            acesso.validar_configuracao_acesso()

    @override_settings(ACESSO_REDES_PERMITIDAS=['10.0.0.0/8', 'nao-e-rede'])
    def test_rede_invalida_levanta_improperly_configured(self):
        with self.assertRaises(ImproperlyConfigured):
            acesso.validar_configuracao_acesso()

    @override_settings(ACESSO_REDES_PERMITIDAS='10.0.0.0/8, 192.168.0.0/16')
    def test_redes_em_string_separada_por_virgula(self):
        _, _, redes = acesso.validar_configuracao_acesso()
        self.assertEqual(len(redes), 2)

    @override_settings(ACESSO_REDES_PERMITIDAS=[])
    def test_lista_vazia_de_redes_e_aceita(self):
        _, _, redes = acesso.validar_configuracao_acesso()
        self.assertEqual(redes, [])


class DiagnosticoStartupTests(SimpleTestCase):
    @override_settings(
        DEBUG=False,
        ACESSO_RESTRITO_ATIVO=False,
        DATABASES={
            'default': {
                'ENGINE': 'django.db.backends.postgresql',
                'NAME': 'gestao',
                'USER': 'usuario_secreto',
                'PASSWORD': 'senha_secreta',
            }
        },
    )
    def test_registra_backend_sem_credenciais_e_avisa_desativacao(self):
        with self.assertLogs('django.startup', level='INFO') as logs:
            registrar_diagnostico_inicial()

        texto = '\n'.join(logs.output)
        self.assertIn('postgresql', texto)
        self.assertIn('gestao', texto)
        self.assertNotIn('usuario_secreto', texto)
        self.assertNotIn('senha_secreta', texto)
        self.assertIn('restrição de horário está desativada', texto)

    @override_settings(
        DEBUG=False,
        ACESSO_RESTRITO_ATIVO=True,
        DATABASES={
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': 'db.sqlite3',
            }
        },
    )
    def test_nao_avisa_quando_restricao_esta_ativa(self):
        with self.assertLogs('django.startup', level='INFO') as logs:
            registrar_diagnostico_inicial()

        self.assertFalse(any('desativada' in linha for linha in logs.output))

    @override_settings(
        DEBUG=True,
        ACESSO_RESTRITO_ATIVO=False,
        DATABASES={
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': 'db.sqlite3',
            }
        },
    )
    def test_nao_avisa_em_debug(self):
        with self.assertLogs('django.startup', level='INFO') as logs:
            registrar_diagnostico_inicial()

        self.assertFalse(any('desativada' in linha for linha in logs.output))
