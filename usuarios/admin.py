from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import HttpResponseRedirect

from .forms import UsuarioAdminCriacaoForm, UsuarioAdminForm
from .models import TentativaAcesso, Usuario
from .regras import (
    MENSAGEM_ULTIMO_ADMIN,
    administradores_ativos,
    validar_exclusao_administradores,
    validar_ultimo_administrador_com_bloqueio,
)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    form = UsuarioAdminForm
    add_form = UsuarioAdminCriacaoForm
    list_display = ['username', 'first_name', 'last_name', 'perfil', 'especialidade', 'ativo', 'deve_trocar_senha']
    list_filter = ['perfil', 'especialidade', 'ativo', 'deve_trocar_senha']
    # ``is_active`` é espelho de ``ativo`` e não aparece no admin: o único
    # controle editável é ``ativo``. O ``UsuarioAdminForm`` também o exclui.
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Informações pessoais', {'fields': ('first_name', 'last_name', 'email')}),
        ('Permissões', {'fields': ('is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Datas importantes', {'fields': ('last_login', 'date_joined')}),
        ('Dados Profissionais', {'fields': ('perfil', 'especialidade', 'registro_profissional', 'telefone', 'ativo', 'deve_trocar_senha', 'senha_alterada_em')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Dados Profissionais', {'fields': ('perfil', 'especialidade', 'registro_profissional', 'telefone')}),
    )
    readonly_fields = ['senha_alterada_em']
    search_fields = ['username', 'first_name', 'last_name', 'email']

    def _e_ultimo_admin(self, obj):
        return (obj.ativo and obj.is_admin() and
                not administradores_ativos().exclude(pk=obj.pk).exists())

    def _protegido_para_solicitante(self, request, obj):
        """Contas master só podem ser alteradas por um solicitante master."""
        return (
            obj is not None
            and obj.is_master()
            and not getattr(request.user, 'is_master', lambda: False)()
        )

    def _pode_gerenciar_master(self, request):
        return getattr(request.user, 'is_master', lambda: False)()

    def get_form(self, request, obj=None, change=False, **kwargs):
        form_base = super().get_form(request, obj, change=change, **kwargs)
        solicitante = request.user

        class FormComSolicitante(form_base):
            def __init__(self, *args, **inner_kwargs):
                inner_kwargs['solicitante'] = solicitante
                super().__init__(*args, **inner_kwargs)

        return FormComSolicitante

    def has_change_permission(self, request, obj=None):
        if self._protegido_para_solicitante(request, obj):
            return False
        return super().has_change_permission(request, obj)

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as erro:
            self.message_user(request, erro.messages[0], messages.ERROR)
            return HttpResponseRedirect(request.get_full_path())

    def save_model(self, request, obj, form, change):
        if change and self._protegido_para_solicitante(request, obj):
            raise PermissionDenied(
                'Apenas usuários master podem editar contas master ou superusuário.'
            )
        with transaction.atomic():
            if change:
                ativo = form.cleaned_data.get('ativo', obj.ativo)
                validar_ultimo_administrador_com_bloqueio(
                    obj,
                    form.cleaned_data.get('perfil', obj.perfil),
                    ativo,
                    ativo,
                    form.cleaned_data.get('is_superuser'),
                )
            super().save_model(request, obj, form, change)

    def response_action(self, request, queryset):
        # Mantém log e exclusão na mesma transação: se a exclusão for
        # bloqueada, os LogEntry de delete_selected também são revertidos.
        with transaction.atomic():
            return super().response_action(request, queryset)

    def has_delete_permission(self, request, obj=None):
        if self._protegido_para_solicitante(request, obj):
            return False
        if obj is not None and self._e_ultimo_admin(obj):
            return False
        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if self._protegido_para_solicitante(request, obj):
            raise PermissionDenied(
                'Apenas usuários master podem excluir contas master ou superusuário.'
            )
        with transaction.atomic():
            try:
                validar_exclusao_administradores([obj.pk])
            except ValidationError:
                raise PermissionDenied(MENSAGEM_ULTIMO_ADMIN)
            super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        usuarios = list(queryset)
        if not self._pode_gerenciar_master(request) and any(
            usuario.is_master() for usuario in usuarios
        ):
            raise PermissionDenied(
                'Apenas usuários master podem excluir contas master ou superusuário.'
            )
        with transaction.atomic():
            try:
                validar_exclusao_administradores(
                    [usuario.pk for usuario in usuarios],
                )
            except ValidationError:
                raise PermissionDenied(MENSAGEM_ULTIMO_ADMIN)
            super().delete_queryset(request, queryset)


@admin.register(TentativaAcesso)
class TentativaAcessoAdmin(admin.ModelAdmin):
    list_display = ['escopo', 'identificador', 'falhas', 'bloqueado_ate', 'ultima_falha', 'criado_em']
    list_filter = ['escopo', 'bloqueado_ate']
    search_fields = ['identificador']
    readonly_fields = ['criado_em']
    actions = ['desbloquear']

    @admin.action(description='Desbloquear tentativas selecionadas')
    def desbloquear(self, request, queryset):
        atualizados = queryset.update(falhas=0, bloqueado_ate=None)
        self.message_user(request, f'{atualizados} registro(s) desbloqueado(s).')
