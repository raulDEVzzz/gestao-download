from unittest import mock

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse

from auditoria.models import LogAuditoria

from .admin import UsuarioAdmin
from .forms import UsuarioAdminForm, UsuarioEdicaoForm
from .models import Usuario
from .regras import (
    validar_exclusao_administradores,
    validar_ultimo_administrador_com_bloqueio,
)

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
        form = self.formulario(self.root, ativo='')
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


class AdminProtegeContasMasterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.master = Usuario.objects.create_superuser(
            username='master_protegido', password='SenhaForte2026!',
            perfil='master', telefone='43999999999',
        )
        cls.admin = Usuario.objects.create_user(
            username='admin_nao_master', password='SenhaForte2026!',
            perfil='admin', telefone='43999999999', is_staff=True,
        )
        permissoes = Permission.objects.filter(
            codename__in=('change_usuario', 'delete_usuario'),
        )
        cls.admin.user_permissions.add(*permissoes)

    def request(self, usuario):
        request = RequestFactory().get('/admin/')
        request.user = usuario
        return request

    def test_admin_comum_nao_altera_conta_master(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        self.assertFalse(admin.has_change_permission(self.request(self.admin), self.master))
        self.assertTrue(admin.has_change_permission(self.request(self.master), self.master))

    def test_admin_comum_nao_exclui_conta_master(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        self.assertFalse(admin.has_delete_permission(self.request(self.admin), self.master))
        self.assertTrue(admin.has_delete_permission(self.request(self.master), self.master))

    def test_save_model_bloqueia_alteracao_de_master_por_admin_comum(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        with self.assertRaises(PermissionDenied):
            admin.save_model(
                self.request(self.admin), self.master, mock.Mock(), change=True,
            )

    def test_admin_comum_nao_ve_hash_da_senha_de_master(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(
            reverse('admin:usuarios_usuario_change', args=[self.master.pk]),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, self.master.password)
        self.assertNotContains(resposta, 'name="_save"')

    def test_delete_model_bloqueia_exclusao_de_master_por_admin_comum(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        with self.assertRaises(PermissionDenied):
            admin.delete_model(self.request(self.admin), self.master)
        self.assertTrue(Usuario.objects.filter(pk=self.master.pk).exists())

    def test_delete_queryset_bloqueia_master_para_admin_comum(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        with self.assertRaises(PermissionDenied):
            admin.delete_queryset(
                self.request(self.admin),
                Usuario.objects.filter(pk=self.master.pk),
            )
        self.assertTrue(Usuario.objects.filter(pk=self.master.pk).exists())

    def test_form_do_admin_comum_nao_oferece_perfil_master(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        form_class = admin.get_form(self.request(self.admin), obj=self.admin, change=True)
        form = form_class()
        self.assertNotIn('master', [valor for valor, _ in form.fields['perfil'].choices])
        self.assertTrue(form.fields['is_superuser'].disabled)

    def test_form_do_master_mantem_opcao_master(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        form_class = admin.get_form(self.request(self.master), obj=self.master, change=True)
        form = form_class()
        self.assertIn('master', [valor for valor, _ in form.fields['perfil'].choices])
        self.assertFalse(form.fields['is_superuser'].disabled)

    def test_form_de_criacao_nao_oferece_perfil_master_ao_admin_comum(self):
        admin = UsuarioAdmin(Usuario, AdminSite())
        form_class = admin.get_form(self.request(self.admin))
        form = form_class()
        self.assertIn('perfil', form.fields)
        self.assertNotIn('master', [valor for valor, _ in form.fields['perfil'].choices])

        form_master = admin.get_form(self.request(self.master))()
        self.assertIn('master', [valor for valor, _ in form_master.fields['perfil'].choices])


class UltimoAdministradorConcorrenciaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_a = Usuario.objects.create_user(
            username='admin_concorrente_a', perfil='admin',
            telefone='43999999999', first_name='A', last_name='Admin',
        )
        cls.admin_b = Usuario.objects.create_user(
            username='admin_concorrente_b', perfil='admin',
            telefone='43999999999', first_name='B', last_name='Admin',
        )
        cls.recepcao = Usuario.objects.create_user(
            username='recepcao_concorrente', perfil='recepcionista',
            telefone='43999999999', first_name='R', last_name='Recepcao',
        )

    def dados_edicao(self, usuario, **extras):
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

    def test_bloqueio_reavalia_administradores_apos_outra_alteracao(self):
        form = UsuarioEdicaoForm(
            data=self.dados_edicao(self.admin_a, perfil='recepcionista'),
            instance=self.admin_a, user=self.admin_a,
        )
        self.assertTrue(form.is_valid(), form.errors)

        Usuario.objects.filter(pk=self.admin_b.pk).update(ativo=False)

        with self.assertRaises(ValidationError):
            validar_ultimo_administrador_com_bloqueio(
                self.admin_a, 'recepcionista', True,
            )

        self.admin_a.refresh_from_db()
        self.assertEqual(self.admin_a.perfil, 'admin')

    def test_bloqueio_permite_quando_ha_outro_admin_ativo(self):
        validar_ultimo_administrador_com_bloqueio(
            self.admin_a, 'recepcionista', True,
        )

    def test_bloqueio_ignora_quem_nao_e_admin(self):
        validar_ultimo_administrador_com_bloqueio(
            self.recepcao, 'recepcionista', False,
        )

    def test_is_active_none_usa_valor_atual_do_banco(self):
        Usuario.objects.filter(pk=self.admin_b.pk).update(ativo=False)
        with self.assertRaises(ValidationError):
            validar_ultimo_administrador_com_bloqueio(
                self.admin_a, 'admin', False,
            )

    def test_view_rejeita_formulario_obsoleto_ao_salvar(self):
        self.client.force_login(self.admin_a)
        validar_real = validar_ultimo_administrador_com_bloqueio

        def corrida(*args, **kwargs):
            Usuario.objects.filter(pk=self.admin_b.pk).update(ativo=False)
            return validar_real(*args, **kwargs)

        with mock.patch(
            'usuarios.views.validar_ultimo_administrador_com_bloqueio',
            side_effect=corrida,
        ):
            resposta = self.client.post(
                reverse('editar_usuario', args=[self.admin_a.pk]),
                self.dados_edicao(self.admin_a, perfil='recepcionista'),
            )

        self.assertEqual(resposta.status_code, 200)
        self.admin_a.refresh_from_db()
        self.assertEqual(self.admin_a.perfil, 'admin')
        self.assertTrue(self.admin_a.ativo)
        self.assertIn(
            'ao menos um administrador ativo',
            str(resposta.context['form'].errors),
        )
        self.assertFalse(LogAuditoria.objects.filter(
            acao=LogAuditoria.ACAO_USUARIO_EDITADO,
        ).exists())

    def test_admin_save_model_rejeita_formulario_obsoleto(self):
        root = Usuario.objects.create_superuser(
            username='root_concorrente', perfil='master',
            telefone='43999999999', first_name='Root', last_name='Admin',
        )
        request = RequestFactory().post('/admin/')
        request.user = root
        admin = UsuarioAdmin(Usuario, AdminSite())
        form_class = admin.get_form(request, obj=self.admin_a, change=True)
        form = form_class(
            data=self.dados_admin(self.admin_a, perfil='recepcionista'),
            instance=self.admin_a,
        )
        self.assertTrue(form.is_valid(), form.errors)

        Usuario.objects.filter(
            pk__in=[self.admin_b.pk, root.pk],
        ).update(ativo=False)

        with self.assertRaises(ValidationError):
            admin.save_model(request, form.instance, form, change=True)

        self.admin_a.refresh_from_db()
        self.assertEqual(self.admin_a.perfil, 'admin')

    def test_admin_delete_model_bloqueia_ultimo_admin(self):
        Usuario.objects.filter(pk=self.admin_b.pk).update(ativo=False)
        request = RequestFactory().post('/admin/')
        request.user = self.admin_a
        admin = UsuarioAdmin(Usuario, AdminSite())

        with self.assertRaises(PermissionDenied):
            admin.delete_model(request, self.admin_a)

        self.assertTrue(Usuario.objects.filter(pk=self.admin_a.pk).exists())

    def test_admin_delete_queryset_bloqueia_quando_remove_todos(self):
        request = RequestFactory().post('/admin/')
        request.user = self.admin_a
        admin = UsuarioAdmin(Usuario, AdminSite())

        with self.assertRaises(PermissionDenied):
            admin.delete_queryset(
                request,
                Usuario.objects.filter(
                    pk__in=[self.admin_a.pk, self.admin_b.pk],
                ),
            )

        self.assertEqual(
            Usuario.objects.filter(
                pk__in=[self.admin_a.pk, self.admin_b.pk],
            ).count(),
            2,
        )

    def test_admin_delete_queryset_permite_quando_sobra_admin(self):
        request = RequestFactory().post('/admin/')
        request.user = self.admin_a
        admin = UsuarioAdmin(Usuario, AdminSite())

        admin.delete_queryset(request, Usuario.objects.filter(pk=self.admin_a.pk))

        self.assertFalse(Usuario.objects.filter(pk=self.admin_a.pk).exists())
        self.assertTrue(Usuario.objects.filter(pk=self.admin_b.pk).exists())

    def test_admin_delete_queryset_permite_remover_dois_com_terceiro_ativo(self):
        admin_c = Usuario.objects.create_user(
            username='admin_concorrente_c', perfil='admin',
            telefone='43999999999', first_name='C', last_name='Admin',
        )
        request = RequestFactory().post('/admin/')
        request.user = self.admin_a
        admin = UsuarioAdmin(Usuario, AdminSite())

        admin.delete_queryset(
            request,
            Usuario.objects.filter(pk__in=[self.admin_a.pk, self.admin_b.pk]),
        )

        self.assertFalse(Usuario.objects.filter(pk__in=[
            self.admin_a.pk, self.admin_b.pk,
        ]).exists())
        self.assertTrue(Usuario.objects.filter(pk=admin_c.pk).exists())

    def test_validar_exclusao_administradores_direto(self):
        with self.assertRaises(ValidationError):
            validar_exclusao_administradores([self.admin_a.pk, self.admin_b.pk])


class UsuarioAdminAcoesEmMassaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.root = Usuario.objects.create_superuser(
            username='root_acao_massa', perfil='master',
            telefone='43999999999', first_name='Root', last_name='Admin',
        )
        cls.alvo = Usuario.objects.create_user(
            username='alvo_acao_massa', perfil='recepcionista',
            telefone='43999999999', first_name='Alvo', last_name='Teste',
        )

    def request_acao(self, acao):
        request = RequestFactory().post(
            '/admin/usuarios/usuario/',
            {
                'action': acao,
                '_selected_action': [str(self.alvo.pk)],
                'select_across': '0',
                'index': '0',
            },
        )
        request.user = self.root
        return request

    def test_acao_em_massa_que_nao_exclui_executa_e_redireciona(self):
        executados = []

        class AdminComAcao(UsuarioAdmin):
            actions = ('acao_marcar',)

            def acao_marcar(self, request, queryset):
                executados.extend(queryset.values_list('pk', flat=True))

        admin = AdminComAcao(Usuario, AdminSite())
        resposta = admin.response_action(
            self.request_acao('acao_marcar'), Usuario.objects.all(),
        )

        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(executados, [self.alvo.pk])
        self.assertTrue(Usuario.objects.filter(pk=self.alvo.pk).exists())

    def test_acao_em_massa_pode_retornar_resposta_propria(self):
        class AdminComAcao(UsuarioAdmin):
            actions = ('acao_resposta',)

            def acao_resposta(self, request, queryset):
                return HttpResponse('acao executada')

        admin = AdminComAcao(Usuario, AdminSite())
        resposta = admin.response_action(
            self.request_acao('acao_resposta'), Usuario.objects.all(),
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.content, b'acao executada')

