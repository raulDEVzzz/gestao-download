from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core import acesso
from .middleware import RestricaoAcessoMiddleware
from .models import Usuario

FUSO = ZoneInfo('America/Sao_Paulo')
SEGUNDA_10H = datetime(2026, 10, 19, 10, 0, tzinfo=FUSO)
SEGUNDA_19H = datetime(2026, 10, 19, 19, 0, tzinfo=FUSO)
SABADO_10H = datetime(2026, 10, 24, 10, 0, tzinfo=FUSO)
DOMINGO_10H = datetime(2026, 10, 25, 10, 0, tzinfo=FUSO)
IP_PERMITIDO = '10.0.0.10'
IP_EXTERNO = '203.0.113.9'
SENHA = 'SenhaAcesso2026!'


class FuncoesAcessoTests(SimpleTestCase):
    @override_settings(
        ACESSO_RESTRITO_ATIVO=True,
        ACESSO_HORARIO_INICIO='08:00',
        ACESSO_HORARIO_FIM='18:00',
        ACESSO_REDES_PERMITIDAS=['10.0.0.0/8'],
    )
    def test_horario_permitido_segunda_a_sexta_entre_inicio_e_fim(self):
        self.assertTrue(acesso.horario_permitido(datetime(2026, 10, 19, 8, 0, tzinfo=FUSO)))
        self.assertTrue(acesso.horario_permitido(datetime(2026, 10, 23, 17, 59, tzinfo=FUSO)))
        self.assertFalse(acesso.horario_permitido(datetime(2026, 10, 19, 7, 59, tzinfo=FUSO)))
        self.assertFalse(acesso.horario_permitido(datetime(2026, 10, 19, 18, 0, tzinfo=FUSO)))
        self.assertFalse(acesso.horario_permitido(SABADO_10H))
        self.assertFalse(acesso.horario_permitido(DOMINGO_10H))

    @override_settings(ACESSO_REDES_PERMITIDAS=['10.0.0.0/8', '192.168.0.0/16', '::1/128'])
    def test_ip_permitido_usa_as_redes_configuradas(self):
        self.assertTrue(acesso.ip_permitido('10.20.30.40'))
        self.assertTrue(acesso.ip_permitido('192.168.1.10'))
        self.assertTrue(acesso.ip_permitido('::1'))
        self.assertFalse(acesso.ip_permitido('203.0.113.9'))
        self.assertFalse(acesso.ip_permitido(''))
        self.assertFalse(acesso.ip_permitido('invalido'))


@override_settings(
    ACESSO_RESTRITO_ATIVO=True,
    ACESSO_HORARIO_INICIO='08:00',
    ACESSO_HORARIO_FIM='18:00',
    ACESSO_REDES_PERMITIDAS=['10.0.0.0/8'],
    TRUSTED_PROXIES=[],
    SESSION_COOKIE_AGE=60 * 60 * 24 * 365,
)
class RestricaoAcessoMiddlewareTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.profissional = Usuario.objects.create_user(
            username='prof_acesso', password=SENHA, perfil='profissional',
        )
        cls.recepcao = Usuario.objects.create_user(
            username='recepcao_acesso', password=SENHA, perfil='recepcionista',
        )
        cls.admin = Usuario.objects.create_user(
            username='admin_acesso', password=SENHA, perfil='admin',
        )
        cls.master = Usuario.objects.create_user(
            username='master_acesso', password=SENHA, perfil='master',
        )

    def get(self, url, agora=SEGUNDA_10H, ip=IP_PERMITIDO, **extra):
        meta = {'REMOTE_ADDR': ip}
        meta.update(extra)
        with patch('usuarios.middleware.timezone.now', return_value=agora):
            return self.client.get(url, **meta)

    def post(self, url, dados=None, agora=SEGUNDA_10H, ip=IP_PERMITIDO, **extra):
        meta = {'REMOTE_ADDR': ip}
        meta.update(extra)
        with patch('usuarios.middleware.timezone.now', return_value=agora):
            return self.client.post(url, dados or {}, **meta)

    @override_settings(ACESSO_RESTRITO_ATIVO=False)
    def test_controle_desligado_nao_bloqueia_profissional(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('dashboard'), agora=SABADO_10H, ip=IP_EXTERNO)
        self.assertEqual(resposta.status_code, 200)

    def test_profissional_em_horario_e_rede_permitidos_acessa(self):
        self.client.force_login(self.profissional)
        self.assertEqual(self.get(reverse('dashboard')).status_code, 200)

    def test_profissional_fora_do_horario_recebe_403_explicativo(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('dashboard'), agora=SEGUNDA_19H)
        self.assertEqual(resposta.status_code, 403)
        self.assertContains(resposta, 'Fora do horário', status_code=403)

    def test_profissional_no_sabado_e_domingo_recebe_403(self):
        self.client.force_login(self.profissional)
        for agora in (SABADO_10H, DOMINGO_10H):
            with self.subTest(agora=agora):
                self.assertEqual(self.get(reverse('dashboard'), agora=agora).status_code, 403)

    def test_profissional_com_ip_fora_da_lista_recebe_403_explicativo(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('dashboard'), ip=IP_EXTERNO)
        self.assertEqual(resposta.status_code, 403)
        self.assertContains(resposta, 'Fora da rede', status_code=403)

    def test_admin_e_master_nunca_sao_bloqueados(self):
        for usuario in (self.admin, self.master):
            with self.subTest(perfil=usuario.perfil):
                self.client.force_login(usuario)
                resposta = self.get(reverse('dashboard'), agora=SABADO_10H, ip=IP_EXTERNO)
                self.assertEqual(resposta.status_code, 200)

    def test_recepcao_e_bloqueada_fora_do_horario(self):
        self.client.force_login(self.recepcao)
        self.assertEqual(self.get(reverse('dashboard'), agora=SEGUNDA_19H).status_code, 403)

    def test_recepcao_nao_e_restringida_por_rede(self):
        self.client.force_login(self.recepcao)
        self.assertEqual(self.get(reverse('dashboard'), ip=IP_EXTERNO).status_code, 200)

    def test_x_forwarded_for_forjado_sem_proxy_confiavel_nao_burla(self):
        self.client.force_login(self.profissional)
        resposta = self.get(
            reverse('dashboard'), ip=IP_EXTERNO, HTTP_X_FORWARDED_FOR=IP_PERMITIDO,
        )
        self.assertEqual(resposta.status_code, 403)

    def test_sessao_ja_autenticada_e_bloqueada_ao_sair_do_horario(self):
        self.client.force_login(self.profissional)
        self.assertEqual(self.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.get(reverse('dashboard'), agora=SEGUNDA_19H).status_code, 403)

    def test_relatorio_fora_do_horario_recebe_403_por_url_direta(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('relatorios_prontuarios'), agora=SEGUNDA_19H)
        self.assertEqual(resposta.status_code, 403)

    def test_relatorio_fora_da_rede_recebe_403_por_url_direta(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('relatorios_prontuarios'), ip=IP_EXTERNO)
        self.assertEqual(resposta.status_code, 403)

    def test_view_de_relatorio_bloqueia_sem_o_middleware(self):
        self.client.force_login(self.profissional)
        with patch.object(
            RestricaoAcessoMiddleware,
            '__call__',
            lambda middleware, request: middleware.get_response(request),
        ):
            resposta = self.get(reverse('relatorios_prontuarios'), agora=SEGUNDA_19H)
        self.assertEqual(resposta.status_code, 403)

    def test_login_e_logout_funcionam_fora_do_horario(self):
        resposta = self.get(reverse('login'), agora=SEGUNDA_19H, ip=IP_EXTERNO)
        self.assertEqual(resposta.status_code, 200)
        resposta = self.post(
            reverse('login'),
            {'username': 'prof_acesso', 'password': SENHA},
            agora=SEGUNDA_19H,
            ip=IP_EXTERNO,
        )
        self.assertRedirects(resposta, reverse('dashboard'), fetch_redirect_response=False)
        self.assertIn('_auth_user_id', self.client.session)
        resposta = self.post(reverse('logout'), agora=SEGUNDA_19H, ip=IP_EXTERNO)
        self.assertRedirects(resposta, reverse('login'), fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(
        ACESSO_HORARIO_INICIO='25:99',
        ACESSO_HORARIO_FIM='invalido',
        ACESSO_REDES_PERMITIDAS=['nao-e-cidr', '10.0.0.0/8'],
    )
    def test_settings_invalidas_nao_derrubam_o_sistema(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('dashboard'), agora=SEGUNDA_10H, ip=IP_PERMITIDO)
        self.assertEqual(resposta.status_code, 200)

    @override_settings(
        ACESSO_HORARIO_INICIO='18:00',
        ACESSO_HORARIO_FIM='08:00',
        ACESSO_REDES_PERMITIDAS=['nao-e-cidr'],
    )
    def test_faixa_invalida_mantem_restricao_sem_erro(self):
        self.client.force_login(self.profissional)
        resposta = self.get(reverse('dashboard'), agora=SEGUNDA_10H, ip=IP_PERMITIDO)
        self.assertEqual(resposta.status_code, 403)
