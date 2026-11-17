from datetime import timedelta

from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from auditoria.models import LogAuditoria
from core import acesso

from . import seguranca
from .models import TentativaAcesso, Usuario

SENHA = 'SenhaAdmin2026!'
IP_PROXY = '10.0.0.1'
IP_REAL = '203.0.113.9'
IP_FALSO = '198.51.100.77'


def requisicao(remote_addr, encaminhado=None):
    meta = {'REMOTE_ADDR': remote_addr}
    if encaminhado is not None:
        meta['HTTP_X_FORWARDED_FOR'] = encaminhado
    return RequestFactory().get('/', **meta)


@override_settings(TRUSTED_PROXIES=[IP_PROXY, '10.0.0.2'])
class ObterIpTests(SimpleTestCase):
    def test_sem_proxy_confiavel_ignora_x_forwarded_for(self):
        request = requisicao(IP_REAL, f'{IP_PROXY}, {IP_FALSO}')
        self.assertEqual(seguranca.obter_ip(request), IP_REAL)

    def test_cadeia_com_ip_falso_ip_real_e_proxy_retorna_ip_real(self):
        request = requisicao(IP_PROXY, f'{IP_FALSO}, {IP_REAL}, 10.0.0.2')
        self.assertEqual(seguranca.obter_ip(request), IP_REAL)

    def test_primeiro_item_forjado_nao_e_usado(self):
        request = requisicao(IP_PROXY, f'{IP_FALSO}, {IP_REAL}')
        self.assertEqual(seguranca.obter_ip(request), IP_REAL)

    def test_cadeia_apenas_com_proxies_retorna_remote_addr(self):
        request = requisicao(IP_PROXY, '10.0.0.2, 10.0.0.1')
        self.assertEqual(seguranca.obter_ip(request), IP_PROXY)

    def test_espacos_e_entradas_vazias_sao_ignorados(self):
        request = requisicao(
            IP_PROXY, f'  {IP_FALSO} , ,  {IP_REAL}  , 10.0.0.2 ',
        )
        self.assertEqual(seguranca.obter_ip(request), IP_REAL)

    def test_entrada_malformada_falha_fechado(self):
        request = requisicao(IP_PROXY, f'{IP_REAL}, nao-e-ip')
        self.assertEqual(seguranca.obter_ip(request), IP_PROXY)

    def test_remote_addr_malformado_nao_e_confiavel(self):
        request = requisicao('nao-e-ip', IP_REAL)
        self.assertEqual(seguranca.obter_ip(request), 'nao-e-ip')

    def test_sem_remote_addr_retorna_vazio(self):
        request = requisicao('', f'{IP_REAL}, {IP_PROXY}')
        self.assertEqual(seguranca.obter_ip(request), '')

    @override_settings(TRUSTED_PROXIES=['10.0.0.0/8'])
    def test_proxies_configurados_por_cidr_sao_descartados(self):
        request = requisicao('10.1.2.3', f'{IP_FALSO}, {IP_REAL}, 10.9.9.9')
        self.assertEqual(seguranca.obter_ip(request), IP_REAL)

    @override_settings(
        TRUSTED_PROXIES=[IP_PROXY],
        ACESSO_REDES_PERMITIDAS=['10.0.0.0/8'],
    )
    def test_ip_forjado_nao_burla_restricao_de_rede(self):
        request = requisicao(IP_PROXY, f'10.0.0.5, {IP_REAL}, {IP_PROXY}')
        ip = seguranca.obter_ip(request)
        self.assertEqual(ip, IP_REAL)
        self.assertFalse(acesso.ip_permitido(ip))


class AdminLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superadmin = Usuario.objects.create_superuser(
            username='superadmin_c01', password=SENHA, perfil='admin',
        )

    def tentar(self, username, password, ip=IP_PROXY, next_url=None):
        dados = {'username': username, 'password': password}
        if next_url:
            dados['next'] = next_url
        return self.client.post(reverse('admin:login'), dados, REMOTE_ADDR=ip)

    def test_sucesso_registra_auditoria_e_autentica(self):
        resposta = self.tentar(
            'superadmin_c01', SENHA, next_url=reverse('admin:index'),
        )
        self.assertRedirects(
            resposta, reverse('admin:index'), fetch_redirect_response=False,
        )
        self.assertIn('_auth_user_id', self.client.session)
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_LOGIN_SUCESSO)
        self.assertEqual(log.usuario, self.superadmin)
        self.assertEqual(log.ip, IP_PROXY)
        self.assertEqual(log.detalhes, {})

    def test_falha_registra_auditoria(self):
        resposta = self.tentar('superadmin_c01', 'errada')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_LOGIN_FALHA)
        self.assertEqual(log.usuario, self.superadmin)
        self.assertEqual(log.ip, IP_PROXY)
        self.assertEqual(log.detalhes, {'username': 'superadmin_c01'})

    def test_usuario_inativo_nao_entra_no_admin_e_gera_falha(self):
        Usuario.objects.filter(pk=self.superadmin.pk).update(
            ativo=False, is_active=False,
        )

        resposta = self.tentar('superadmin_c01', SENHA)

        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        tentativa = TentativaAcesso.objects.get(
            escopo='usuario', identificador='superadmin_c01',
        )
        self.assertEqual(tentativa.falhas, 1)
        self.assertTrue(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_LOGIN_FALHA).exists()
        )

    @override_settings(LIMITES_BLOQUEIO_USUARIO=[(3, 900)])
    def test_falhas_bloqueiam_usuario_e_impedem_sucesso(self):
        for _ in range(3):
            self.assertEqual(self.tentar('superadmin_c01', 'errada').status_code, 200)

        tentativa = TentativaAcesso.objects.get(
            escopo='usuario', identificador='superadmin_c01',
        )
        self.assertEqual(tentativa.falhas, 3)
        self.assertIsNotNone(tentativa.bloqueado_ate)

        resposta = self.tentar('superadmin_c01', SENHA)
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

        tentativa.refresh_from_db()
        self.assertEqual(tentativa.falhas, 3)
        self.assertEqual(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_LOGIN_FALHA).count(),
            3,
        )

    @override_settings(LIMITES_BLOQUEIO_IP=[(2, 900)])
    def test_falhas_bloqueiam_ip_e_outros_usuarios(self):
        Usuario.objects.create_superuser(
            username='outro_c01', password=SENHA, perfil='admin',
        )
        for indice in range(2):
            self.assertEqual(
                self.tentar(f'fantasma_{indice}', 'errada').status_code, 200,
            )

        tentativa = TentativaAcesso.objects.get(escopo='ip', identificador=IP_PROXY)
        self.assertEqual(tentativa.falhas, 2)
        self.assertIsNotNone(tentativa.bloqueado_ate)

        resposta = self.tentar('outro_c01', SENHA)
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    @override_settings(LIMITES_BLOQUEIO_USUARIO=[(3, 900)])
    def test_sucesso_zera_falhas_do_usuario(self):
        for _ in range(2):
            self.tentar('superadmin_c01', 'errada')

        resposta = self.tentar('superadmin_c01', SENHA)
        self.assertEqual(resposta.status_code, 302)

        tentativa = TentativaAcesso.objects.get(
            escopo='usuario', identificador='superadmin_c01',
        )
        self.assertEqual(tentativa.falhas, 0)
        self.assertIsNone(tentativa.bloqueado_ate)

    @override_settings(LIMITES_BLOQUEIO_IP=[(3, 900)])
    def test_sucesso_reduz_ip_sem_zerar_protecao_contra_spraying(self):
        for indice in range(2):
            self.tentar(f'fantasma_spray_{indice}', 'errada')

        self.assertEqual(
            self.tentar('superadmin_c01', SENHA).status_code,
            302,
        )
        tentativa_ip = TentativaAcesso.objects.get(
            escopo='ip', identificador=IP_PROXY,
        )
        self.assertEqual(tentativa_ip.falhas, 1)

        self.client.logout()
        for indice in range(2, 4):
            self.tentar(f'fantasma_spray_{indice}', 'errada')
        tentativa_ip.refresh_from_db()
        self.assertEqual(tentativa_ip.falhas, 3)
        self.assertIsNotNone(tentativa_ip.bloqueado_ate)

        resposta = self.tentar('superadmin_c01', SENHA)
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')


@override_settings(
    LIMITES_BLOQUEIO_USUARIO=[(5, 15 * 60), (10, 60 * 60), (15, 24 * 60 * 60)],
    JANELA_OBSERVACAO_FALHAS=24 * 60 * 60,
)
class ExpiracaoFalhasTests(TestCase):
    def test_falhas_antigas_expiram_quando_nao_ha_bloqueio_ativo(self):
        agora = timezone.now()
        for _ in range(4):
            seguranca.registrar_falha('usuario', 'antigo', agora=agora)

        tentativa = seguranca.registrar_falha(
            'usuario', 'antigo', agora=agora + timedelta(hours=25),
        )

        self.assertEqual(tentativa.falhas, 1)
        self.assertIsNone(tentativa.bloqueado_ate)

    def test_falhas_dentro_da_janela_continuam_contando(self):
        agora = timezone.now()
        for _ in range(4):
            seguranca.registrar_falha('usuario', 'recente', agora=agora)

        tentativa = seguranca.registrar_falha(
            'usuario', 'recente', agora=agora + timedelta(hours=23),
        )

        self.assertEqual(tentativa.falhas, 5)
        self.assertEqual(
            tentativa.bloqueado_ate,
            agora + timedelta(hours=23, minutes=15),
        )

    def test_bloqueio_vigente_nao_e_removido_quando_a_janela_expira(self):
        agora = timezone.now()
        bloqueado_ate = agora + timedelta(hours=48)
        TentativaAcesso.objects.create(
            escopo='usuario', identificador='bloqueado',
            falhas=5, ultima_falha=agora, bloqueado_ate=bloqueado_ate,
        )

        with override_settings(LIMITES_BLOQUEIO_USUARIO=[(10, 48 * 60 * 60)]):
            tentativa = seguranca.registrar_falha(
                'usuario', 'bloqueado', agora=agora + timedelta(hours=25),
            )

        self.assertEqual(tentativa.falhas, 6)
        self.assertEqual(tentativa.bloqueado_ate, bloqueado_ate)
        self.assertIsNotNone(
            seguranca.bloqueio_ativo(
                'usuario', 'bloqueado', agora=agora + timedelta(hours=25),
            )
        )

    def test_degraus_de_15_minutos_1_hora_e_24_horas(self):
        agora = timezone.now()
        for indice in range(1, 16):
            tentativa = seguranca.registrar_falha(
                'usuario', 'degraus', agora=agora,
            )
            if indice == 5:
                self.assertEqual(
                    tentativa.bloqueado_ate,
                    agora + timedelta(minutes=15),
                )
            elif indice == 10:
                self.assertEqual(
                    tentativa.bloqueado_ate,
                    agora + timedelta(hours=1),
                )
            elif indice == 15:
                self.assertEqual(
                    tentativa.bloqueado_ate,
                    agora + timedelta(hours=24),
                )
