from datetime import timedelta
from io import StringIO

from django.contrib.admin.sites import AdminSite
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .admin import TentativaAcessoAdmin, UsuarioAdmin
from . import seguranca
from .forms import UsuarioCriacaoForm
from .models import TentativaAcesso, Usuario


class UsuarioTelefoneTests(TestCase):
    def dados(self, **extras):
        dados = dict(
            username='novo_usuario', first_name='Novo', last_name='Usuario',
            email='novo@example.com', perfil='profissional', especialidade='',
            registro_profissional='', telefone='43999999999',
            password1='SenhaForte2026!', password2='SenhaForte2026!',
        )
        dados.update(extras)
        return dados

    def test_telefone_obrigatorio(self):
        for valor in ['', '   ']:
            form = UsuarioCriacaoForm(data=self.dados(telefone=valor))
            self.assertFalse(form.is_valid())
            self.assertIn('telefone', form.errors)

    def test_telefone_formatado_e_normalizado(self):
        form = UsuarioCriacaoForm(data=self.dados(telefone='43 99999 9999'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['telefone'], '(43) 99999-9999')


class SenhaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_senha', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )
        cls.usuario = Usuario.objects.create_user(
            username='usuario_senha', password='SenhaAtual2026!', perfil='recepcionista',
            telefone='43999999999',
        )

    def dados_novo_usuario(self):
        return dict(
            username='novo_senha', first_name='Novo', last_name='Usuario',
            email='novo@example.com', perfil='recepcionista', especialidade='',
            registro_profissional='', telefone='43999999999',
            password1='SenhaForte2026!', password2='SenhaForte2026!',
        )

    def dados_troca(self, nova='SenhaNova2026!'):
        return dict(
            old_password='SenhaAtual2026!',
            new_password1=nova,
            new_password2=nova,
        )

    def test_admin_cria_usuario_com_flag_ativa(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('criar_usuario'), self.dados_novo_usuario())
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        usuario = Usuario.objects.get(username='novo_senha')
        self.assertTrue(usuario.deve_trocar_senha)
        self.assertIsNone(usuario.senha_alterada_em)

    def test_usuario_existente_nao_e_forcado(self):
        self.client.force_login(self.usuario)
        self.assertFalse(self.usuario.deve_trocar_senha)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_senha_provisoria_redireciona(self):
        Usuario.objects.filter(pk=self.usuario.pk).update(deve_trocar_senha=True)
        self.client.force_login(self.usuario)
        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('alterar_senha'))
        self.assertRedirects(self.client.get(reverse('lista_usuarios')), reverse('alterar_senha'))
        self.client.logout()
        resposta = self.client.post(reverse('login'), {
            'username': 'usuario_senha', 'password': 'SenhaAtual2026!',
        })
        self.assertRedirects(resposta, reverse('alterar_senha'))

    def test_logout_funciona_com_flag_ativa(self):
        Usuario.objects.filter(pk=self.usuario.pk).update(deve_trocar_senha=True)
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('logout'))
        self.assertRedirects(resposta, reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_troca_senha_limpa_flag_e_mantem_sessao(self):
        Usuario.objects.filter(pk=self.usuario.pk).update(deve_trocar_senha=True)
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('alterar_senha'), self.dados_troca())
        self.assertRedirects(resposta, reverse('dashboard'))
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.deve_trocar_senha)
        self.assertIsNotNone(self.usuario.senha_alterada_em)
        self.assertTrue(self.usuario.check_password('SenhaNova2026!'))
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_perfil_permite_alterar_senha_a_qualquer_momento(self):
        self.client.force_login(self.usuario)
        self.assertContains(self.client.get(reverse('perfil')), reverse('alterar_senha'))
        resposta = self.client.post(reverse('alterar_senha'), self.dados_troca())
        self.assertRedirects(resposta, reverse('dashboard'))
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.deve_trocar_senha)
        self.assertIsNotNone(self.usuario.senha_alterada_em)
        self.assertTrue(self.usuario.check_password('SenhaNova2026!'))

    def test_senha_fraca_e_rejeitada(self):
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('alterar_senha'), self.dados_troca('123'))
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('new_password2', resposta.context['form'].errors)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('SenhaAtual2026!'))
        self.assertIsNone(self.usuario.senha_alterada_em)

    def test_admin_reseta_senha_sem_exibir_a_temporaria(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('redefinir_senha', args=[self.usuario.pk]), {
            'nova_senha': 'TempSenha2026!', 'confirmacao': 'TempSenha2026!',
        })
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.deve_trocar_senha)
        self.assertTrue(self.usuario.check_password('TempSenha2026!'))
        self.assertNotContains(self.client.get(reverse('lista_usuarios')), 'TempSenha2026!')
        self.client.logout()
        resposta = self.client.post(reverse('login'), {
            'username': 'usuario_senha', 'password': 'TempSenha2026!',
        })
        self.assertRedirects(resposta, reverse('alterar_senha'))

    def test_admin_reset_exige_perfil_administrativo(self):
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('redefinir_senha', args=[self.admin.pk]), {
            'nova_senha': 'TempSenha2026!', 'confirmacao': 'TempSenha2026!',
        })
        self.assertEqual(resposta.status_code, 403)

    def test_admin_reset_rejeita_senha_fraca(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('redefinir_senha', args=[self.usuario.pk]), {
            'nova_senha': '123', 'confirmacao': '123',
        })
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('nova_senha', resposta.context['form'].errors)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('SenhaAtual2026!'))
        self.assertFalse(self.usuario.deve_trocar_senha)

    def test_admin_exibe_flag_no_django_admin(self):
        self.assertIn('deve_trocar_senha', UsuarioAdmin.list_display)
        campos = [campo for _, opcoes in UsuarioAdmin.fieldsets for campo in opcoes['fields']]
        self.assertIn('deve_trocar_senha', campos)


class ForcaBrutaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            username='alvo_login', password='SenhaCorreta2026!', perfil='recepcionista',
            telefone='43999999999',
        )
        cls.outro = Usuario.objects.create_user(
            username='outro_login', password='SenhaCorreta2026!', perfil='recepcionista',
            telefone='43999999999',
        )
        cls.inativo = Usuario.objects.create_user(
            username='inativo_login', password='SenhaCorreta2026!', perfil='recepcionista',
            telefone='43999999999', ativo=False,
        )
        cls.superadmin = Usuario.objects.create_superuser(
            username='superadmin_login', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )

    def tentar(self, username, password, ip='10.0.0.10', extra=None):
        meta = {'REMOTE_ADDR': ip}
        if extra:
            meta.update(extra)
        return self.client.post(reverse('login'), {'username': username, 'password': password}, **meta)

    def mensagens(self, response):
        return [str(mensagem) for mensagem in response.context['messages']]

    def test_cinco_falhas_bloqueia_mesmo_com_senha_correta(self):
        for _ in range(5):
            self.tentar('alvo_login', 'errada')
        tentativa = TentativaAcesso.objects.get(escopo='usuario', identificador='alvo_login')
        self.assertEqual(tentativa.falhas, 5)
        self.assertIsNotNone(tentativa.bloqueado_ate)
        resposta = self.tentar('alvo_login', 'SenhaCorreta2026!')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    def test_bloqueio_expira_com_relogio_simulado(self):
        agora = timezone.now()
        for _ in range(5):
            seguranca.registrar_falha('usuario', 'alvo_login', agora=agora)
        self.assertIsNotNone(
            seguranca.bloqueio_ativo('usuario', 'alvo_login', agora=agora + timedelta(minutes=14))
        )
        self.assertIsNone(
            seguranca.bloqueio_ativo('usuario', 'alvo_login', agora=agora + timedelta(minutes=16))
        )

    def test_sucesso_zera_escopo_do_usuario(self):
        for _ in range(4):
            self.tentar('alvo_login', 'errada')
        resposta = self.tentar('alvo_login', 'SenhaCorreta2026!')
        self.assertRedirects(resposta, reverse('dashboard'))
        tentativa = TentativaAcesso.objects.get(escopo='usuario', identificador='alvo_login')
        self.assertEqual(tentativa.falhas, 0)
        self.assertIsNone(tentativa.bloqueado_ate)
        tentativa_ip = TentativaAcesso.objects.get(escopo='ip', identificador='10.0.0.10')
        self.assertEqual(tentativa_ip.falhas, 4)

    def test_mensagem_igual_para_usuario_inexistente_e_senha_errada(self):
        resposta_usuario = self.tentar('alvo_login', 'errada')
        resposta_inexistente = self.tentar('nao_existe_login', 'errada')
        self.assertEqual(
            self.mensagens(resposta_usuario),
            self.mensagens(resposta_inexistente),
        )
        self.assertIn('Usuário ou senha inválidos.', self.mensagens(resposta_usuario))

    def test_usuario_inativo_recebe_mesma_mensagem_generica(self):
        resposta = self.tentar('inativo_login', 'SenhaCorreta2026!')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn('Usuário ou senha inválidos.', self.mensagens(resposta))

    def test_ip_tem_limite_maior_e_bloqueia_outros_usuarios(self):
        for indice in range(19):
            self.tentar(f'fantasma_{indice}', 'errada', ip='10.0.0.20')
        tentativa_ip = TentativaAcesso.objects.get(escopo='ip', identificador='10.0.0.20')
        self.assertEqual(tentativa_ip.falhas, 19)
        self.assertIsNone(tentativa_ip.bloqueado_ate)
        self.assertRedirects(
            self.tentar('alvo_login', 'SenhaCorreta2026!', ip='10.0.0.20'),
            reverse('dashboard'),
        )
        self.client.logout()
        self.tentar('alvo_login', 'errada', ip='10.0.0.20')
        resposta = self.tentar('outro_login', 'SenhaCorreta2026!', ip='10.0.0.20')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    def test_usuario_bloqueado_nao_escapa_por_outro_ip(self):
        for _ in range(5):
            self.tentar('alvo_login', 'errada', ip='10.0.0.40')
        resposta = self.tentar('alvo_login', 'SenhaCorreta2026!', ip='10.0.0.41')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    def test_x_forwarded_for_forjado_e_ignorado_sem_proxy_confiavel(self):
        self.tentar(
            'alvo_login', 'errada', ip='10.0.0.30',
            extra={'HTTP_X_FORWARDED_FOR': '203.0.113.9'},
        )
        tentativa = TentativaAcesso.objects.get(escopo='ip')
        self.assertEqual(tentativa.identificador, '10.0.0.30')

    @override_settings(TRUSTED_PROXIES=['10.0.0.30'])
    def test_x_forwarded_for_e_usado_por_proxy_confiavel(self):
        self.tentar(
            'alvo_login', 'errada', ip='10.0.0.30',
            extra={'HTTP_X_FORWARDED_FOR': '203.0.113.9'},
        )
        tentativa = TentativaAcesso.objects.get(escopo='ip')
        self.assertEqual(tentativa.identificador, '203.0.113.9')

    def test_admin_desbloqueia_tentativa(self):
        tentativa = TentativaAcesso.objects.create(
            escopo='usuario', identificador='alvo_login', falhas=5,
            bloqueado_ate=timezone.now() + timedelta(minutes=15),
            ultima_falha=timezone.now(),
        )
        self.client.force_login(self.superadmin)
        resposta = self.client.post(reverse('admin:usuarios_tentativaacesso_changelist'), {
            'action': 'desbloquear',
            '_selected_action': [tentativa.pk],
        })
        self.assertEqual(resposta.status_code, 302)
        tentativa.refresh_from_db()
        self.assertEqual(tentativa.falhas, 0)
        self.assertIsNone(tentativa.bloqueado_ate)

    def test_comando_limpa_registros_antigos(self):
        antiga = TentativaAcesso.objects.create(
            escopo='usuario', identificador='antiga', falhas=2,
            ultima_falha=timezone.now() - timedelta(days=31),
        )
        recente = TentativaAcesso.objects.create(
            escopo='usuario', identificador='recente', falhas=2,
            ultima_falha=timezone.now(),
        )
        saida = StringIO()
        call_command('limpar_tentativas_login', '--dias', '30', stdout=saida)
        self.assertFalse(TentativaAcesso.objects.filter(pk=antiga.pk).exists())
        self.assertTrue(TentativaAcesso.objects.filter(pk=recente.pk).exists())
        self.assertIn('1', saida.getvalue())

    def test_admin_lista_bloqueios(self):
        self.assertIn('bloqueado_ate', TentativaAcessoAdmin.list_display)
        self.assertIn('desbloquear', TentativaAcessoAdmin.actions)


class PermissoesPorPerfilTests(TestCase):
    def test_recepcao_recebe_somente_as_novas_capacidades(self):
        recepcao = Usuario(perfil='recepcionista')
        self.assertTrue(recepcao.pode_cadastrar_pacientes())
        self.assertTrue(recepcao.pode_analisar_vinculos())
        self.assertTrue(recepcao.pode_gerenciar_parceiros())
        self.assertTrue(recepcao.pode_acessar_financeiro())
        self.assertTrue(recepcao.pode_gerenciar_financeiro())
        self.assertTrue(recepcao.pode_gerar_relatorios())
        self.assertFalse(recepcao.is_admin())
        self.assertFalse(recepcao.is_profissional())

    def test_profissional_mantem_apenas_relatorios_entre_as_capacidades_administrativas(self):
        profissional = Usuario(perfil='profissional')
        self.assertTrue(profissional.pode_gerar_relatorios())
        self.assertFalse(profissional.pode_cadastrar_pacientes())
        self.assertFalse(profissional.pode_analisar_vinculos())
        self.assertFalse(profissional.pode_gerenciar_parceiros())
        self.assertFalse(profissional.pode_acessar_financeiro())
        self.assertFalse(profissional.pode_gerenciar_financeiro())

    def test_admin_e_master_mantem_todas_as_capacidades(self):
        for perfil in ['admin', 'master']:
            with self.subTest(perfil=perfil):
                usuario = Usuario(perfil=perfil)
                self.assertTrue(usuario.pode_cadastrar_pacientes())
                self.assertTrue(usuario.pode_analisar_vinculos())
                self.assertTrue(usuario.pode_gerenciar_parceiros())
                self.assertTrue(usuario.pode_acessar_financeiro())
                self.assertTrue(usuario.pode_gerenciar_financeiro())
                self.assertTrue(usuario.pode_gerar_relatorios())
