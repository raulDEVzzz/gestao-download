from importlib import import_module

from django.apps import apps
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory, TestCase
from django.urls import reverse

from auditoria.models import LogAuditoria

from .admin import UsuarioAdmin
from .models import Usuario


class SincronizacaoAtivoIsActiveTests(TestCase):
    def test_desativar_sincroniza_os_dois_campos(self):
        usuario = Usuario.objects.create_user(
            username='sincroniza_desativar', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
        )
        self.assertTrue(usuario.is_active)

        usuario.ativo = False
        usuario.save()

        usuario.refresh_from_db()
        self.assertFalse(usuario.ativo)
        self.assertFalse(usuario.is_active)

    def test_reativar_sincroniza_os_dois_campos(self):
        usuario = Usuario.objects.create_user(
            username='sincroniza_reativar', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999', ativo=False,
        )
        self.assertFalse(usuario.is_active)

        usuario.ativo = True
        usuario.save()

        usuario.refresh_from_db()
        self.assertTrue(usuario.ativo)
        self.assertTrue(usuario.is_active)

    def test_update_fields_de_ativo_inclui_is_active(self):
        usuario = Usuario.objects.create_user(
            username='sincroniza_update_fields', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
        )

        usuario.ativo = False
        usuario.save(update_fields=['ativo'])

        usuario.refresh_from_db()
        self.assertFalse(usuario.ativo)
        self.assertFalse(usuario.is_active)


class AutenticacaoContaDesativadaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            username='conta_desativada', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
        )
        cls.superadmin = Usuario.objects.create_superuser(
            username='super_desativado', password='SenhaForte2026!',
            perfil='master', telefone='43999999999',
        )

    def desativar(self, usuario):
        usuario.ativo = False
        usuario.save(update_fields=['ativo'])
        usuario.refresh_from_db()

    def test_aplicacao_nao_autentica_conta_desativada(self):
        self.desativar(self.usuario)

        resposta = self.client.post(reverse('login'), {
            'username': 'conta_desativada',
            'password': 'SenhaForte2026!',
        })

        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_nao_autentica_conta_desativada(self):
        self.desativar(self.superadmin)

        resposta = self.client.post(reverse('admin:login'), {
            'username': 'super_desativado',
            'password': 'SenhaForte2026!',
            'next': reverse('admin:index'),
        })

        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)


class AdminNaoCriaDivergenciaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.root = Usuario.objects.create_superuser(
            username='root_divergencia', password='SenhaForte2026!',
            perfil='master', telefone='43999999999',
            first_name='Root', last_name='Admin',
        )
        cls.alvo = Usuario.objects.create_user(
            username='alvo_divergencia', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
            first_name='Alvo', last_name='Teste',
        )

    def request(self):
        request = RequestFactory().get('/admin/')
        request.user = self.root
        return request

    def dados_admin(self, usuario, **extras):
        dados = {
            'username': usuario.username,
            'first_name': usuario.first_name or 'Nome',
            'last_name': usuario.last_name or 'Sobrenome',
            'email': usuario.email or '',
            'perfil': usuario.perfil,
            'especialidade': usuario.especialidade or '',
            'registro_profissional': usuario.registro_profissional or '',
            'telefone': usuario.telefone or '43999999999',
            'ativo': 'on',
            'is_staff': 'on' if usuario.is_staff else '',
            'is_superuser': 'on' if usuario.is_superuser else '',
            'groups': [],
            'user_permissions': [],
            'deve_trocar_senha': '',
            'date_joined_0': '2026-01-01',
            'date_joined_1': '00:00:00',
            'last_login_0': '2026-01-01',
            'last_login_1': '00:00:00',
            'is_active': 'on',
        }
        dados.update(extras)
        return dados

    def formulario(self, usuario, **extras):
        request = self.request()
        admin = UsuarioAdmin(Usuario, AdminSite())
        form_class = admin.get_form(request, obj=usuario, change=True)
        return admin, form_class(
            data=self.dados_admin(usuario, **extras), instance=usuario,
        )

    def test_form_do_admin_nao_expoe_is_active(self):
        admin, form = self.formulario(self.alvo)

        self.assertNotIn('is_active', form.fields)
        self.assertNotIn('is_active', admin.get_fields(self.request(), self.alvo))

    def test_desativar_com_is_active_marcado_nao_cria_divergencia(self):
        admin, form = self.formulario(self.alvo, ativo='', is_active='on')
        self.assertTrue(form.is_valid(), form.errors)

        request = RequestFactory().post('/admin/')
        request.user = self.root
        admin.save_model(request, form.instance, form, change=True)

        self.alvo.refresh_from_db()
        self.assertFalse(self.alvo.ativo)
        self.assertFalse(self.alvo.is_active)

    def test_reativar_com_is_active_desmarcado_nao_cria_divergencia(self):
        Usuario.objects.filter(pk=self.alvo.pk).update(ativo=False, is_active=False)
        self.alvo.refresh_from_db()

        admin, form = self.formulario(self.alvo, ativo='on', is_active='')
        self.assertTrue(form.is_valid(), form.errors)

        request = RequestFactory().post('/admin/')
        request.user = self.root
        admin.save_model(request, form.instance, form, change=True)

        self.alvo.refresh_from_db()
        self.assertTrue(self.alvo.ativo)
        self.assertTrue(self.alvo.is_active)


class EdicaoUsuarioSincronizaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_sincroniza', password='SenhaForte2026!',
            perfil='admin', telefone='43999999999',
            first_name='Admin', last_name='Sincroniza',
        )
        cls.alvo = Usuario.objects.create_user(
            username='alvo_sincroniza', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
            first_name='Alvo', last_name='Sincroniza',
        )

    def dados(self, usuario, **extras):
        dados = {
            'username': usuario.username,
            'first_name': usuario.first_name or 'Nome',
            'last_name': usuario.last_name or 'Sobrenome',
            'email': usuario.email or '',
            'perfil': usuario.perfil,
            'especialidade': usuario.especialidade or '',
            'registro_profissional': usuario.registro_profissional or '',
            'telefone': usuario.telefone or '43999999999',
            'ativo': 'on' if usuario.ativo else '',
        }
        dados.update(extras)
        return dados

    def test_desativacao_pela_tela_sincroniza_os_dois_campos(self):
        self.client.force_login(self.admin)

        resposta = self.client.post(
            reverse('editar_usuario', args=[self.alvo.pk]),
            self.dados(self.alvo, ativo=''),
        )

        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.alvo.refresh_from_db()
        self.assertFalse(self.alvo.ativo)
        self.assertFalse(self.alvo.is_active)
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_USUARIO_DESATIVADO)
        self.assertFalse(log.detalhes['alvo_ativo'])

    def test_reativacao_pela_tela_sincroniza_os_dois_campos(self):
        Usuario.objects.filter(pk=self.alvo.pk).update(ativo=False, is_active=False)
        self.alvo.refresh_from_db()
        self.client.force_login(self.admin)

        resposta = self.client.post(
            reverse('editar_usuario', args=[self.alvo.pk]),
            self.dados(self.alvo, ativo='on'),
        )

        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.alvo.refresh_from_db()
        self.assertTrue(self.alvo.ativo)
        self.assertTrue(self.alvo.is_active)
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_USUARIO_REATIVADO)
        self.assertTrue(log.detalhes['alvo_ativo'])


class MigracaoAtivoIsActiveTests(TestCase):
    def test_alinhamento_conservador(self):
        alinhar = import_module(
            'usuarios.migrations.0006_sincroniza_ativo_is_active'
        ).alinhar_ativo_is_active

        divergente_ativo = Usuario.objects.create_user(
            username='migracao_ativo', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
        )
        Usuario.objects.filter(pk=divergente_ativo.pk).update(is_active=False)

        divergente_inativo = Usuario.objects.create_user(
            username='migracao_inativo', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
        )
        Usuario.objects.filter(pk=divergente_inativo.pk).update(ativo=False)

        ativo = Usuario.objects.create_user(
            username='migracao_ativo_ok', password='SenhaForte2026!',
            perfil='recepcionista', telefone='43999999999',
        )

        alinhar(apps, None)

        divergente_ativo.refresh_from_db()
        divergente_inativo.refresh_from_db()
        ativo.refresh_from_db()
        self.assertFalse(divergente_ativo.ativo)
        self.assertFalse(divergente_ativo.is_active)
        self.assertFalse(divergente_inativo.ativo)
        self.assertFalse(divergente_inativo.is_active)
        self.assertTrue(ativo.ativo)
        self.assertTrue(ativo.is_active)
