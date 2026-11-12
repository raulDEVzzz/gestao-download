from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase

from .admin import UsuarioAdmin
from .forms import UsuarioAdminForm, UsuarioEdicaoForm
from .models import Usuario

MENSAGEM = 'ao menos um administrador ativo'


class UltimoAdministradorFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='unico_admin', perfil='admin', telefone='43999999999',
        )
        cls.outro_admin = Usuario.objects.create_user(
            username='segundo_admin', perfil='master', telefone='43999999999',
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
            'ativo': 'on',
        }
        dados.update(extras)
        return dados

    def test_ultimo_admin_nao_pode_ser_desativado(self):
        Usuario.objects.filter(pk=self.outro_admin.pk).update(ativo=False)
        form = UsuarioEdicaoForm(data=self.dados(self.admin, ativo=''), instance=self.admin, user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM, form.errors['ativo'][0])
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.ativo)

    def test_ultimo_admin_nao_pode_ser_rebaixado(self):
        Usuario.objects.filter(pk=self.outro_admin.pk).update(ativo=False)
        form = UsuarioEdicaoForm(
            data=self.dados(self.admin, perfil='recepcionista'), instance=self.admin, user=self.admin,
        )
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM, form.errors['perfil'][0])

    def test_ultimo_admin_nao_pode_desativar_a_si_mesmo(self):
        Usuario.objects.filter(pk=self.outro_admin.pk).update(ativo=False)
        form = UsuarioEdicaoForm(data=self.dados(self.admin, ativo=''), instance=self.admin, user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM, form.errors['ativo'][0])

    def test_com_dois_admins_ativos_e_permitido_desativar_um(self):
        form = UsuarioEdicaoForm(data=self.dados(self.admin, ativo=''), instance=self.admin, user=self.admin)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.ativo)

    def test_com_dois_admins_ativos_e_permitido_rebaixar_um(self):
        form = UsuarioEdicaoForm(
            data=self.dados(self.admin, perfil='recepcionista'), instance=self.admin, user=self.admin,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.perfil, 'recepcionista')

    def test_perfil_master_conta_como_administrador(self):
        Usuario.objects.filter(pk=self.outro_admin.pk).update(ativo=False)
        form = UsuarioEdicaoForm(
            data=self.dados(self.admin, perfil='master'), instance=self.admin, user=self.outro_admin,
        )
        self.assertTrue(form.is_valid(), form.errors)


class UltimoAdministradorAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.root = Usuario.objects.create_superuser(
            username='root_django', perfil='master', telefone='43999999999',
        )
        cls.admin = Usuario.objects.create_user(
            username='admin_django', perfil='admin', telefone='43999999999',
        )
        cls.outro_admin = Usuario.objects.create_user(
            username='outro_django', perfil='admin', telefone='43999999999',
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
            'ativo': 'on',
            'is_active': 'on',
            'is_staff': 'on' if usuario.is_staff else '',
            'is_superuser': 'on' if usuario.is_superuser else '',
            'groups': [],
            'user_permissions': [],
            'deve_trocar_senha': '',
            'date_joined_0': '2026-01-01',
            'date_joined_1': '00:00:00',
            'last_login_0': '2026-01-01',
            'last_login_1': '00:00:00',
        }
        dados.update(extras)
        return dados

    def formulario(self, usuario, **extras):
        request = RequestFactory().get('/admin/')
        request.user = self.root
        admin = UsuarioAdmin(Usuario, AdminSite())
        form_class = admin.get_form(request, obj=usuario, change=True)
        return form_class(data=self.dados(usuario, **extras), instance=usuario)

    def test_admin_django_bloqueia_desativar_ultimo(self):
        Usuario.objects.filter(pk__in=[self.admin.pk, self.outro_admin.pk]).update(ativo=False)
        form = self.formulario(self.root, is_active='')
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM, str(form.errors))

    def test_admin_django_bloqueia_rebaixar_ultimo(self):
        Usuario.objects.filter(pk__in=[self.root.pk, self.outro_admin.pk]).update(ativo=False)
        form = UsuarioAdminForm(data=self.dados(self.admin, perfil='recepcionista'), instance=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM, str(form.errors))

    def test_admin_django_permite_com_dois_admins_ativos(self):
        form = self.formulario(self.root, ativo='')
        self.assertTrue(form.is_valid(), form.errors)

    def test_admin_django_bloqueia_remover_superuser_do_ultimo(self):
        Usuario.objects.filter(pk__in=[self.admin.pk, self.outro_admin.pk]).update(ativo=False)
        Usuario.objects.filter(pk=self.root.pk).update(perfil='recepcionista')
        form = self.formulario(self.root, perfil='recepcionista', is_superuser='')
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM, str(form.errors))

    def test_admin_django_nao_exclui_ultimo_admin(self):
        Usuario.objects.filter(pk__in=[self.admin.pk, self.outro_admin.pk]).update(ativo=False)
        request = RequestFactory().get('/admin/')
        request.user = self.root
        admin = UsuarioAdmin(Usuario, AdminSite())
        self.assertFalse(admin.has_delete_permission(request, self.root))
        with self.assertRaises(PermissionDenied):
            admin.delete_queryset(request, Usuario.objects.filter(pk=self.root.pk))
        self.assertTrue(Usuario.objects.filter(pk=self.root.pk).exists())

    def test_admin_django_exclui_quando_ha_outro_admin_ativo(self):
        request = RequestFactory().get('/admin/')
        request.user = self.root
        admin = UsuarioAdmin(Usuario, AdminSite())
        self.assertTrue(admin.has_delete_permission(request, self.root))
        admin.delete_queryset(request, Usuario.objects.filter(pk=self.root.pk))
        self.assertFalse(Usuario.objects.filter(pk=self.root.pk).exists())
