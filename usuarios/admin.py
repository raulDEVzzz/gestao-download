from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied
from .forms import UsuarioAdminForm
from .models import TentativaAcesso, Usuario
from .regras import MENSAGEM_ULTIMO_ADMIN, administradores_ativos


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    form = UsuarioAdminForm
    list_display = ['username', 'first_name', 'last_name', 'perfil', 'especialidade', 'ativo', 'deve_trocar_senha']
    list_filter = ['perfil', 'especialidade', 'ativo', 'deve_trocar_senha']
    fieldsets = UserAdmin.fieldsets + (
        ('Dados Profissionais', {'fields': ('perfil', 'especialidade', 'registro_profissional', 'telefone', 'ativo', 'deve_trocar_senha', 'senha_alterada_em')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Dados Profissionais', {'fields': ('perfil', 'especialidade', 'registro_profissional', 'telefone')}),
    )
    readonly_fields = ['senha_alterada_em']
    search_fields = ['username', 'first_name', 'last_name', 'email']

    def _e_ultimo_admin(self, obj):
        return (obj.ativo and obj.is_active and obj.is_admin() and
                not administradores_ativos().exclude(pk=obj.pk).exists())

    def has_delete_permission(self, request, obj=None):
        if obj is not None and self._e_ultimo_admin(obj):
            return False
        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if self._e_ultimo_admin(obj):
            raise PermissionDenied(MENSAGEM_ULTIMO_ADMIN)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        ids = list(queryset.values_list('pk', flat=True))
        if (administradores_ativos().filter(pk__in=ids).exists() and
                not administradores_ativos().exclude(pk__in=ids).exists()):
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
